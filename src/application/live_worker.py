"""The live worker: plan from the database, fetch, store, report.

It keeps no cursor. Every turn reads the calendar, the last observations and the
quota again, so a restart repeats nothing.
"""

import json
import logging
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Protocol

from src.application.errors import (
    DailyLimitReached,
    ProviderAuthError,
    ProviderConfigError,
    ProviderError,
    QuotaExceeded,
    RateLimited,
)
from src.application.ingest_seasons import storable_rows
from src.application.jobs import neutral_code
from src.application.ports import (
    FetchedPayload,
    LiveBatch,
    LiveSighting,
    LiveStorePort,
    Params,
    PayloadSource,
    RawPayload,
    RawPayloadStore,
    RunState,
)
from src.domain.live_plan import (
    CLOSE_LOOKBACK,
    CloseDate,
    DateHistory,
    FetchCalendar,
    Plan,
    PollLive,
    Wait,
    WaitReason,
    WatchedMatch,
    plan,
)
from src.domain.quota import QuotaPolicy, UsageSnapshot

# A long wait is slept in pieces of this size, each with a heartbeat.
HEARTBEAT = timedelta(seconds=30)
_MAX_BACKOFF = timedelta(minutes=15)
_POLL_COMMAND = "live poll"
_QUOTA_STOPS = (QuotaExceeded, RateLimited, DailyLimitReached)
# Waiting does not repair these: somebody has to change the configuration.
_FATAL = (ProviderAuthError, ProviderConfigError)

logger = logging.getLogger(__name__)


class WorkerState(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    NO_QUOTA = "no_quota"
    STOPPED = "stopped"


class StopReason(StrEnum):
    DEADLINE = "deadline"
    INTERRUPTED = "interrupted"
    LOCK_LOST = "lock_lost"


class LockLost(Exception):
    """Another worker may be running: nothing more is asked or written."""


@dataclass(frozen=True)
class WorkerStatus:
    heartbeat_at: datetime
    state: WorkerState
    interval: timedelta | None = None
    next_poll_at: datetime | None = None
    error_code: str | None = None


@dataclass(frozen=True)
class FeedAnswer:
    endpoint: str
    params: Params
    fetched: FetchedPayload


@dataclass
class _Failures:
    """Consecutive failures of one origin and the code of the last."""

    count: int = 0
    code: str | None = None


class LiveFeed(Protocol):
    name: str  # the provider recorded with everything it answers

    def live(self) -> FeedAnswer: ...

    def day(self, day: date) -> FeedAnswer: ...


class LiveSchedule(Protocol):
    def matches(self, since: datetime, until: datetime) -> list[WatchedMatch]: ...

    def history(self, days: Sequence[date]) -> dict[date, DateHistory]: ...

    def report(self, status: WorkerStatus) -> None: ...


class WorkerLock(Protocol):
    def held(self) -> bool: ...


def date_command(day: date) -> str:
    """The run of one date request; failed ones bound its retries."""
    return f"live date {day.isoformat()}"


def _log(level: int, event: str, **fields: object) -> None:
    """One JSON line of names, counts and codes. Never payloads or keys."""
    logger.log(level, json.dumps({"event": event, **fields}, default=str))


@dataclass(kw_only=True)
class LiveWorker:
    feed: LiveFeed
    raw: RawPayloadStore
    live: LiveStorePort
    schedule: LiveSchedule
    lock: WorkerLock
    # Publishes the date answers stored in bronze and still pending, if any.
    publish_calendar: Callable[[], None]
    parse_live: Callable[[object], LiveBatch]
    usage: Callable[[], UsageSnapshot]
    policy: QuotaPolicy
    clock: Callable[[], datetime]
    sleep: Callable[[float], None]
    # Failures worth retrying besides the provider's, such as the database's.
    transient: tuple[type[Exception], ...] = ()
    # Stores the predictions still missing and returns how many; None while the
    # in-play version is not registered. Without it nothing is predicted.
    predict: Callable[[], int | None] | None = None

    def __post_init__(self) -> None:
        # Apart: a wait shows the database works, not that the provider does.
        self._provider = _Failures()
        self._storage = _Failures()
        self._last = WorkerStatus(self.clock(), WorkerState.PAUSED)
        # What a restart, or a failure, left without prediction.
        self._catch_up = True
        self._told_unregistered = False

    def run(self, until: datetime | None = None) -> StopReason:
        """Until the deadline, Ctrl+C or a lost lock. Fatal errors are raised."""
        retriable: tuple[type[Exception], ...] = (
            *_QUOTA_STOPS,
            ProviderError,
            *self.transient,
        )
        try:
            while until is None or self.clock() < until:
                try:
                    self._turn(until)
                except (LockLost, *_FATAL):
                    raise
                except retriable as error:
                    self._survive(error, until)
        except LockLost:
            _log(logging.ERROR, "lock_lost")
            return StopReason.LOCK_LOST
        except KeyboardInterrupt:
            self._stopped()
            return StopReason.INTERRUPTED
        except Exception as error:
            self._stopped(neutral_code(error))
            raise
        self._stopped()
        return StopReason.DEADLINE

    def _check_lock(self) -> None:
        """Before every request and every write."""
        if not self.lock.held():
            raise LockLost

    def _turn(self, until: datetime | None) -> None:
        self._check_lock()
        # Also covers a calendar saved just before a crash or a database cut.
        self.publish_calendar()
        if self._catch_up:
            self._predict()
        now = self.clock()
        today = now.date()
        days = [today - timedelta(days=n) for n in range(CLOSE_LOOKBACK.days + 1)]
        matches = self.schedule.matches(
            now - CLOSE_LOOKBACK - timedelta(days=1), now + timedelta(days=1)
        )
        found = plan(
            now, matches, self.schedule.history(days), self.usage(), self.policy
        )
        action = found.action
        if isinstance(action, Wait):
            # The turn is complete: the database answered all of it.
            self._storage = _Failures()
            self._report(self._waiting(found, action))
            self._nap(action.until, until)
            return
        self._report(self._status(found, WorkerState.ACTIVE))
        if isinstance(action, PollLive):
            self._poll()
        elif isinstance(action, (FetchCalendar, CloseDate)):
            self._date(action.day)
        self._provider, self._storage = _Failures(), _Failures()

    @property
    def _error(self) -> str | None:
        return self._storage.code or self._provider.code

    def _status(self, found: Plan, state: WorkerState) -> WorkerStatus:
        return WorkerStatus(
            self.clock(), state, found.interval, found.next_poll_at, self._error
        )

    def _waiting(self, found: Plan, action: Wait) -> WorkerStatus:
        state = {
            WaitReason.BETWEEN_POLLS: WorkerState.ACTIVE,
            WaitReason.NO_MATCHES: WorkerState.PAUSED,
            WaitReason.NO_QUOTA: WorkerState.NO_QUOTA,
            WaitReason.BLOCKED: WorkerState.NO_QUOTA,
        }[action.reason]
        return self._status(found, state)

    def _report(self, status: WorkerStatus) -> None:
        self._check_lock()
        self._last = status
        self.schedule.report(status)

    def _stopped(self, error_code: str | None = None) -> None:
        """Best effort: the database may be what failed."""
        with suppress(Exception):
            if self.lock.held():
                self.schedule.report(
                    WorkerStatus(
                        self.clock(),
                        WorkerState.STOPPED,
                        error_code=error_code or self._error,
                    )
                )

    def _nap(self, wake: datetime, until: datetime | None) -> None:
        """At most one heartbeat long; the next turn plans again."""
        now = self.clock()
        if until is not None:
            wake = min(wake, until)
        # Never less than a second: a plan due right now must not spin.
        pause = max(min(wake - now, HEARTBEAT), timedelta(seconds=1))
        self.sleep(pause.total_seconds())

    def _survive(self, error: Exception, until: datetime | None) -> None:
        """Back off, keeping the heartbeat, after a failure that may pass."""
        code = neutral_code(error)
        provider = isinstance(error, (ProviderError, *_QUOTA_STOPS))
        failures = self._provider if provider else self._storage
        failures.count, failures.code = failures.count + 1, code
        # A quota stop needs no more: the ledger holds it and the plan waits.
        delay = HEARTBEAT
        if not isinstance(error, _QUOTA_STOPS):
            delay = min(HEARTBEAT * 2 ** min(failures.count - 1, 10), _MAX_BACKOFF)
        _log(
            logging.WARNING,
            "turn_failed",
            error_code=code,
            retry_in_seconds=round(delay.total_seconds()),
        )
        wake = self.clock() + delay
        while self.clock() < wake and (until is None or self.clock() < until):
            self._check_lock()
            # The database may be what failed; the next beat tries again.
            with suppress(*self.transient):
                self.schedule.report(
                    WorkerStatus(
                        self.clock(),
                        (
                            WorkerState.NO_QUOTA
                            if isinstance(error, _QUOTA_STOPS)
                            else WorkerState.PAUSED
                        ),
                        self._last.interval,
                        self._last.next_poll_at,
                        code,
                    )
                )
            self._nap(wake, until)

    def _fetch(self, command: str, ask: Callable[[], FeedAnswer]) -> FeedAnswer:
        """One request with its run, its answer stored in bronze."""
        self._check_lock()
        run_id = self.raw.start_run(self.feed.name, command)
        sent = 1
        try:
            self._check_lock()
            answer = ask()
            rows = storable_rows(answer.fetched)
            self._check_lock()
            stored = self.raw.save(
                run_id,
                RawPayload(
                    self.feed.name,
                    answer.endpoint,
                    answer.params,
                    answer.fetched.observed_at,
                    PayloadSource.API,
                    answer.fetched.results,
                    rows,
                ),
            )
        except LockLost:
            raise
        except BaseException as error:
            if isinstance(error, QuotaExceeded):
                sent = 0
            # Ctrl+C is no failure: it must not use up one of a date's retries.
            stopped = isinstance(error, _QUOTA_STOPS) or not isinstance(
                error, Exception
            )
            state = RunState.STOPPED if stopped else RunState.FAILED
            with suppress(Exception):
                self.raw.finish_run(run_id, state, sent, 0, neutral_code(error))
            raise
        self.raw.finish_run(run_id, RunState.SUCCEEDED, sent, int(stored))
        _log(logging.INFO, "fetched", command=command, rows=len(rows), new=stored)
        return answer

    def _poll(self) -> None:
        answer = self._fetch(_POLL_COMMAND, self.feed.live)
        batch = self.parse_live(answer.fetched.response)
        self._check_lock()
        record = self.live.record(
            LiveSighting(
                self.feed.name,
                answer.params,
                answer.fetched.observed_at,
                batch.readings,
            )
        )
        _log(
            logging.WARNING if batch.rejected or record.unknown else logging.INFO,
            "live_recorded",
            observations=record.observations,
            states=record.states,
            unknown=len(record.unknown),
            rejected=len(batch.rejected),
        )
        self._predict()

    def _predict(self) -> None:
        """A failure loses nothing: the states stay and the next turn asks again."""
        if self.predict is None:
            return
        self._check_lock()
        try:
            stored = self.predict()
        except LockLost:
            raise
        except Exception as error:
            self._catch_up = True
            _log(logging.WARNING, "prediction_failed", error_code=neutral_code(error))
            return
        self._catch_up = False
        if stored:
            _log(logging.INFO, "live_predicted", predictions=stored)
        elif stored is None and not self._told_unregistered:
            self._told_unregistered = True
            _log(logging.WARNING, "in_play_version_not_registered")

    def _date(self, day: date) -> None:
        self._fetch(date_command(day), lambda: self.feed.day(day))
        self._check_lock()
        self.publish_calendar()
