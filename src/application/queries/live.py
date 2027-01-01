"""Today's matches as the live worker left them. Nothing here asks the provider.

A None is unknown and stays None; it is never turned into zero.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Protocol

from src.application.queries.common import (
    Clock,
    Freshness,
    Scope,
    decode_cursor,
    encode_cursor,
    freshness_of,
)
from src.application.queries.fixtures import Ref
from src.application.queries.upcoming import (
    CountingRows,
    Outcomes,
    UpcomingPrediction,
    describe,
)
from src.domain.fixtures import FINISHED_STATUSES
from src.domain.live_plan import MATCH_WINDOW, MIN_INTERVAL, NOT_PLAYED
from src.domain.quota import Purpose, QuotaPolicy

API_PROVIDER = "api_football"
REPLAY_PROVIDER = "synthetic_replay"
# The worker writes a heartbeat at least every 30 seconds while it runs.
HEARTBEAT_LIMIT = timedelta(minutes=2)
# More changes behind than this and reading everything again is cheaper.
BACKLOG = 200
_HISTORY = "live_history"
_INTERRUPTED = frozenset({"SUSP", "INT"})
# Without a kickoff time yet: still to be played.
_NOT_PLAYED = NOT_PLAYED - {"TBD"}
# Where a newer observation could still change what is shown.
_OPEN = frozenset({"in_play", "interrupted", "unconfirmed"})


@dataclass(frozen=True)
class Pair:
    home: int
    away: int


@dataclass(frozen=True)
class InPlay:
    """The stored answer for one state: probabilities or why there are none."""

    model_version: str
    probabilities: Outcomes | None
    unavailable_reason: str | None
    computed_at: datetime


@dataclass(frozen=True)
class LiveState:
    revision_no: int
    status: str
    minute: int | None
    added_time: int | None
    score: Pair | None
    red_cards: Pair | None
    observed_at: datetime  # when this state was first seen
    corrected: bool
    minute_regressed: bool
    prediction: InPlay | None


@dataclass(frozen=True)
class LiveMatchRow:
    id: int
    kickoff_at: datetime
    league: Ref
    season: str
    home: Ref
    away: Ref
    calendar_status: str
    calendar_at: datetime
    result: Pair | None  # at 90 minutes, from the calendar
    state: LiveState | None  # the one the latest observation saw
    seen_at: datetime | None  # the latest observation
    corrected: bool  # any of its states took a goal back
    pre_match: CountingRows | None


@dataclass(frozen=True)
class WorkerRow:
    state: str
    heartbeat_at: datetime
    interval_seconds: int | None
    next_poll_at: datetime | None
    error_code: str | None


@dataclass(frozen=True)
class QuotaRow:
    """Requests of the last 24 hours in the local ledger."""

    used_live: int
    used_total: int
    blocked_until: datetime | None


@dataclass(frozen=True)
class Window:
    now: datetime
    since: datetime  # kickoffs from this instant
    until: datetime  # and before this one
    day: date
    day_start: datetime


@dataclass(frozen=True)
class LiveSnapshot:
    """Everything of one instant, last_sequence included."""

    synthetic: bool
    worker: WorkerRow | None
    quota: QuotaRow
    last_sequence: int
    last_poll_at: datetime | None  # the latest live answer, whoever it held
    matches: Sequence[LiveMatchRow]


@dataclass(frozen=True)
class LiveHistory:
    synthetic: bool
    observed_at: datetime | None  # the latest observation of the match
    states: Sequence[LiveState]
    scope: Scope


@dataclass(frozen=True)
class Change:
    sequence: int
    fixture_id: int
    change_type: str  # state or prediction


class LiveQueries(Protocol):
    def live(self, window: Callable[[bool, WorkerRow | None], Window]) -> LiveSnapshot:
        """The window depends on what the database holds, so it is asked back."""
        ...

    def history(self, fixture_id: int, after: int, limit: int) -> LiveHistory:
        """States of one match by revision number; ResourceNotFound without it."""
        ...

    def changes_after(self, after: int) -> tuple[int, Sequence[Change]]:
        """The last sequence, and up to BACKLOG changes that follow `after`."""
        ...


@dataclass(frozen=True)
class WorkerView:
    state: str
    alive: bool
    heartbeat_at: datetime
    interval_seconds: int | None
    next_poll_at: datetime | None
    error_code: str | None


@dataclass(frozen=True)
class LiveQuota:
    used: int
    limit: int
    remaining: int
    blocked_until: datetime | None


@dataclass(frozen=True)
class LiveSeen:
    status: str
    minute: int | None
    added_time: int | None
    score: Pair | None
    red_cards: Pair | None
    observed_at: datetime  # the latest observation
    changed_at: datetime  # when this content was first seen
    corrected: bool
    minute_regressed: bool


@dataclass(frozen=True)
class LiveMatch:
    id: int
    kickoff_at: datetime
    league: Ref
    season: str
    home: Ref
    away: Ref
    status: str
    phase: str
    stale: bool
    result: Pair | None
    live: LiveSeen | None
    prediction: InPlay | None
    unavailable_reason: str | None
    pre_match: UpcomingPrediction | None


@dataclass(frozen=True)
class LiveBoard:
    date: date
    generated_at: datetime
    synthetic: bool
    stale: bool
    last_sequence: int
    worker: WorkerView | None
    quota: LiveQuota
    items: tuple[LiveMatch, ...]
    as_of: datetime | None
    source: tuple[str, ...]


def provider_of(synthetic: bool) -> str:
    """A replay only runs against a test database, so one replayed match marks it."""
    return REPLAY_PROVIDER if synthetic else API_PROVIDER


def _effective_status(row: LiveMatchRow) -> str:
    """The newer of the calendar and the live state says how the match is."""
    if row.state is not None and row.seen_at and row.seen_at > row.calendar_at:
        return row.state.status
    return row.calendar_status


def _phase(
    row: LiveMatchRow, status: str, last_poll_at: datetime | None, now: datetime
) -> str:
    if row.calendar_status in FINISHED_STATUSES or status in FINISHED_STATUSES:
        return "finished"
    if status in _NOT_PLAYED:
        return "not_played"
    # Gone from the latest answer: not finished until the day is closed.
    if row.seen_at is not None and last_poll_at is not None:
        if last_poll_at > row.seen_at:
            return "unconfirmed"
    # Never seen live, and too long after the kickoff to still be on.
    if row.seen_at is None and now >= row.kickoff_at + MATCH_WINDOW:
        return "unconfirmed"
    if status in _INTERRUPTED:
        return "interrupted"
    if status not in ("NS", "TBD"):
        return "in_play"
    return "unconfirmed" if now >= row.kickoff_at + MATCH_WINDOW else "scheduled"


def _is_stale(
    row: LiveMatchRow, phase: str, alive: bool, interval: timedelta, now: datetime
) -> bool:
    """No observation for more than twice the interval in force (S09 design)."""
    limit = 2 * interval
    if phase == "scheduled":
        return now - row.kickoff_at > limit
    if phase not in _OPEN:
        return False
    return not alive or row.seen_at is None or now - row.seen_at > limit


def _match(
    row: LiveMatchRow,
    last_poll_at: datetime | None,
    alive: bool,
    interval: timedelta,
    now: datetime,
) -> LiveMatch:
    status = _effective_status(row)
    phase = _phase(row, status, last_poll_at, now)
    live = prediction = None
    reason: str | None = "not_observed"
    state = row.state
    if state is not None and row.seen_at is not None:
        live = LiveSeen(
            state.status,
            state.minute,
            state.added_time,
            state.score,
            state.red_cards,
            row.seen_at,
            state.observed_at,
            row.corrected,
            state.minute_regressed,
        )
        prediction, reason = _answer(state.prediction)
    return LiveMatch(
        row.id,
        row.kickoff_at,
        row.league,
        row.season,
        row.home,
        row.away,
        status,
        phase,
        _is_stale(row, phase, alive, interval, now),
        row.result,
        live,
        prediction,
        reason,
        describe(row.pre_match) if row.pre_match else None,
    )


def _answer(found: InPlay | None) -> tuple[InPlay | None, str | None]:
    if found is None:
        return None, "not_computed"
    if found.probabilities is None:
        return None, found.unavailable_reason
    return found, None


class GetLiveBoard:
    """Today is the calendar day in the presentation time zone."""

    def __init__(
        self, queries: LiveQueries, policy: QuotaPolicy, clock: Clock, zone: tzinfo
    ) -> None:
        self._queries = queries
        self._policy = policy
        self._clock = clock
        self._zone = zone

    def _window(self, synthetic: bool, worker: WorkerRow | None) -> Window:
        now = self._clock()
        # A replay lives in simulated time: its worker's heartbeat is its clock.
        if synthetic and worker is not None:
            now = worker.heartbeat_at
        day = now.astimezone(self._zone).date()
        start, end = (
            datetime.combine(d, time(), self._zone).astimezone(now.tzinfo)
            for d in (day, day + timedelta(days=1))
        )
        # Further back for a match that started yesterday and may still be on.
        return Window(now, start - MATCH_WINDOW, end, day, start)

    def execute(self) -> LiveBoard:
        used: list[Window] = []

        def window(synthetic: bool, worker: WorkerRow | None) -> Window:
            used.append(self._window(synthetic, worker))
            return used[-1]

        found = self._queries.live(window)
        [asked] = used
        now, worker = asked.now, found.worker
        alive, interval, view = False, MIN_INTERVAL, None
        if worker is not None:
            alive = (
                worker.state != "stopped"
                and now - worker.heartbeat_at <= HEARTBEAT_LIMIT
            )
            if worker.interval_seconds is not None:
                interval = timedelta(seconds=worker.interval_seconds)
            view = WorkerView(
                worker.state,
                alive,
                worker.heartbeat_at,
                worker.interval_seconds,
                worker.next_poll_at,
                worker.error_code,
            )
        items = []
        for row in found.matches:
            item = _match(row, found.last_poll_at, alive, interval, now)
            if row.kickoff_at >= asked.day_start or item.phase in _OPEN:
                items.append(item)
        limit = self._policy.share(Purpose.LIVE)
        quota = found.quota
        remaining = min(
            limit - quota.used_live, self._policy.daily_budget - quota.used_total
        )
        return LiveBoard(
            date=asked.day,
            generated_at=now,
            synthetic=found.synthetic,
            stale=not alive or any(item.stale for item in items),
            last_sequence=found.last_sequence,
            worker=view,
            quota=LiveQuota(
                quota.used_live, limit, max(0, remaining), quota.blocked_until
            ),
            items=tuple(items),
            as_of=max(
                (i.live.observed_at for i in items if i.live is not None), default=None
            ),
            source=(provider_of(found.synthetic),) if items else (),
        )


@dataclass(frozen=True)
class HistoryItem(LiveState):
    unavailable_reason: str | None = None


@dataclass(frozen=True)
class HistoryPage:
    fixture_id: int
    synthetic: bool
    items: tuple[HistoryItem, ...]
    next_cursor: str | None
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


def _history_item(state: LiveState) -> HistoryItem:
    prediction, reason = _answer(state.prediction)
    item = replace(state, prediction=prediction)
    return HistoryItem(**vars(item), unavailable_reason=reason)


class GetLiveHistory:
    def __init__(self, queries: LiveQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self, fixture_id: int, cursor: str | None, limit: int) -> HistoryPage:
        bound = {"fixture": fixture_id}
        after = 0
        if cursor is not None:
            after = decode_cursor(cursor, _HISTORY, bound)[1]
        found = self._queries.history(fixture_id, after, limit + 1)
        shown = found.states[:limit]
        following = None
        if len(found.states) > limit:
            following = encode_cursor(_HISTORY, bound, ("", shown[-1].revision_no))
        return HistoryPage(
            fixture_id,
            found.synthetic,
            tuple(map(_history_item, shown)),
            following,
            found.observed_at,
            (provider_of(found.synthetic),) if found.observed_at else (),
            freshness_of(found.scope, self._clock()),
        )


def catch_up(
    cursor: int | None, head: int, changes: Sequence[Change]
) -> tuple[list[Change] | None, int]:
    """What a listener at `cursor` gets, and where it ends up. None: reset.

    A reset follows a position that cannot be resumed: none, ahead of the
    database, too far behind, or with a number missing after it.
    """
    if cursor is None or cursor > head or head - cursor > BACKLOG:
        return None, head
    found = [c for c in changes if c.sequence > cursor]
    if [c.sequence for c in found] != list(range(cursor + 1, head + 1)):
        return None, head
    return found, head
