"""Pre-match features from what was known at each cutoff (sprint 04, ADR 011).

Pure: known results and requests in, feature values out. A whole history and a
single match go through the same walk, so there is nothing to keep in step.
"""

import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.domain.fixtures import FINISHED_STATUSES

FEATURE_VERSION = "pre_match-1"
CUTOFF_BEFORE_KICKOFF = timedelta(minutes=60)
# A downloaded history is taken as known this long after kickoff.
KNOWN_AFTER_KICKOFF = timedelta(hours=24)
# No result can be known before its match could have ended.
SHORTEST_MATCH = timedelta(minutes=90)
ELO_START = 1500.0
ELO_K = 20.0
ELO_HOME_ADVANTAGE = 60.0
WINDOWS = (5, 10)
VENUE_WINDOW = 5
REST_LIMIT_DAYS = 30
CONGESTION = timedelta(days=14)

Calendar = Mapping[tuple[str, str], AbstractSet[int]]
"""Teams of each (league, season), from the calendar published beforehand."""


@dataclass(frozen=True)
class EloParameters:
    """The defaults are pre_match-1; other values are only for model tuning."""

    k: float = ELO_K
    home_advantage: float = ELO_HOME_ADVANTAGE


PRE_MATCH_ELO = EloParameters()


class FeatureLeak(Exception):
    """DQ05: something later than the cutoff reached the features."""


@dataclass(frozen=True)
class ResultRevision:
    """One stored revision of a fixture, finished or not."""

    fixture_id: int
    league: str
    season: str
    home: int
    away: int
    kickoff: datetime
    status: str
    goals_home: int | None  # 90 minutes
    goals_away: int | None
    available_at: datetime
    sequence: tuple[str, int]  # orders revisions observed at the same instant
    counts_for_form: bool  # regular season of a league; otherwise only dates

    @property
    def finished(self) -> bool:
        return (
            self.status in FINISHED_STATUSES
            and self.goals_home is not None
            and self.goals_away is not None
        )

    @property
    def order(self) -> tuple[datetime, tuple[str, int]]:
        return self.available_at, self.sequence


@dataclass(frozen=True)
class FeatureRequest:
    fixture_id: int
    home: int
    away: int
    league: str
    season: str
    kickoff: datetime

    @property
    def cutoff(self) -> datetime:
        return self.kickoff - CUTOFF_BEFORE_KICKOFF


@dataclass(frozen=True)
class FeatureRow:
    fixture_id: int
    cutoff: datetime
    input_hash: str
    values: dict[str, float | int | None]


@dataclass(frozen=True)
class _Match:
    """A known result. Its fields are everything the features can depend on."""

    fixture_id: int
    league: str
    season: str
    home: int
    away: int
    kickoff: datetime
    goals_home: int
    goals_away: int
    counts_for_form: bool

    @property
    def key(self) -> tuple[datetime, int]:
        return self.kickoff, self.fixture_id


@dataclass(frozen=True)
class _Change:
    known_at: datetime
    fixture_id: int
    step: int  # order among the changes of this fixture
    match: _Match | None  # None removes the result


def _utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _sha(value: object) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def _known_result(revision: ResultRevision) -> _Match | None:
    if not revision.finished:
        return None
    assert revision.goals_home is not None and revision.goals_away is not None
    return _Match(
        revision.fixture_id,
        revision.league,
        revision.season,
        revision.home,
        revision.away,
        revision.kickoff.astimezone(UTC),
        revision.goals_home,
        revision.goals_away,
        revision.counts_for_form,
    )


def _fixture_changes(revisions: Sequence[ResultRevision]) -> list[_Change]:
    """When the known version of one fixture changes, and to what."""
    ordered = sorted(revisions, key=lambda r: r.order)
    first = next((i for i, r in enumerate(ordered) if r.finished), None)
    if first is None:
        return []
    # A kickoff corrected later tells when the match was really played, so its
    # result cannot have been known before that.
    played = max(r.kickoff for r in ordered[first:])
    known = []
    for index, revision in enumerate(ordered):
        known_at = revision.available_at
        if index == first:
            known_at = min(known_at, played + KNOWN_AFTER_KICKOFF)
        if revision.finished:
            known_at = max(known_at, played + SHORTEST_MATCH)
        known.append((known_at, revision))
    changes: list[_Change] = []
    newest = None
    current: _Match | None = None
    for known_at, revision in sorted(known, key=lambda k: (k[0], k[1].order)):
        # The latest observation known so far wins, whenever it became known.
        if newest is not None and revision.order <= newest:
            continue
        newest = revision.order
        match = _known_result(revision)
        if match != current:
            changes.append(_Change(known_at, revision.fixture_id, len(changes), match))
            current = match
    return changes


def _changes(revisions: Iterable[ResultRevision]) -> list[_Change]:
    fixtures: dict[int, list[ResultRevision]] = {}
    for revision in revisions:
        fixtures.setdefault(revision.fixture_id, []).append(revision)
    return sorted(
        (c for group in fixtures.values() for c in _fixture_changes(group)),
        key=lambda c: (
            c.known_at,
            c.step,
            c.match.kickoff if c.match else c.known_at,
            c.fixture_id,
        ),
    )


def result_known_at(revisions: Iterable[ResultRevision]) -> dict[int, datetime]:
    """When the latest result of each fixture became known."""
    latest = {change.fixture_id: change for change in _changes(revisions)}
    return {fid: c.known_at for fid, c in latest.items() if c.match is not None}


@dataclass(frozen=True)
class _Played:
    scored: int
    conceded: int
    at_home: bool

    @property
    def points(self) -> int:
        if self.scored > self.conceded:
            return 3
        return 1 if self.scored == self.conceded else 0


class _League:
    """Form and Elo of one league: its known results folded in kickoff order."""

    def __init__(self, league: str, calendar: Calendar, elo: EloParameters) -> None:
        self._elo = elo
        self._league = league
        self._calendar = calendar
        self._seasons = sorted(s for code, s in calendar if code == league)
        self.results: dict[int, _Match] = {}
        self._reset()

    def _reset(self) -> None:
        self.ratings: dict[int, float] = {}
        self.played: dict[int, list[_Played]] = {}
        self.digest = _sha(self._league)
        self.last: tuple[datetime, int] | None = None
        self.stale = False

    def teams(self, season: str) -> AbstractSet[int]:
        return self._calendar.get((self._league, season), frozenset())

    def add(self, match: _Match) -> None:
        self.results[match.fixture_id] = match
        if self.last is not None and match.key < self.last:
            self.stale = True
        if not self.stale:
            self._fold(match)

    def remove(self, fixture_id: int) -> None:
        del self.results[fixture_id]
        self.stale = True

    def refresh(self) -> None:
        """Rebuild from the known results rather than patching."""
        if not self.stale:
            return
        self._reset()
        for match in sorted(self.results.values(), key=lambda m: m.key):
            self._fold(match)

    def rating(self, team: int, season: str) -> float:
        if team in self.ratings:
            return self.ratings[team]
        if not self._seasons or season <= self._seasons[0]:
            return ELO_START
        previous = str(int(season) - 1)
        departed = self.teams(previous) - self.teams(season)
        known = [self.ratings[t] for t in departed if t in self.ratings]
        return math.fsum(known) / len(known) if known else ELO_START

    def _fold(self, match: _Match) -> None:
        home = self.rating(match.home, match.season)
        away = self.rating(match.away, match.season)
        expected = 1 / (1 + 10 ** ((away - home - self._elo.home_advantage) / 400))
        margin = match.goals_home - match.goals_away
        score = 1.0 if margin > 0 else 0.5 if margin == 0 else 0.0
        change = self._elo.k * (score - expected)
        self.ratings[match.home] = home + change
        self.ratings[match.away] = away - change
        self.played.setdefault(match.home, []).append(
            _Played(match.goals_home, match.goals_away, True)
        )
        self.played.setdefault(match.away, []).append(
            _Played(match.goals_away, match.goals_home, False)
        )
        self.last = match.key
        self.digest = _sha(
            [
                self.digest,
                match.fixture_id,
                match.season,
                _utc(match.kickoff),
                match.home,
                match.away,
                match.goals_home,
                match.goals_away,
            ]
        )


def _average(values: Sequence[int], window: int) -> float | None:
    if len(values) < window:
        return None
    return sum(values[-window:]) / window


def _form(played: Sequence[_Played], at_home: bool) -> dict[str, float | None]:
    series = {
        "goals_for": [p.scored for p in played],
        "goals_against": [p.conceded for p in played],
        "points": [p.points for p in played],
    }
    form = {
        f"{name}_avg_{window}": _average(values, window)
        for name, values in series.items()
        for window in WINDOWS
    }
    venue = [p.points for p in played if p.at_home is at_home]
    form[f"venue_points_avg_{VENUE_WINDOW}"] = _average(venue, VENUE_WINDOW)
    return form


class _Timeline:
    def __init__(self, calendar: Calendar, elo: EloParameters) -> None:
        self._elo = elo
        self._calendar = calendar
        self._leagues: dict[str, _League] = {}
        self._known: dict[int, _Match] = {}
        self._dates: dict[int, dict[int, datetime]] = {}  # team, fixture, kickoff

    def _league(self, code: str) -> _League:
        if code not in self._leagues:
            self._leagues[code] = _League(code, self._calendar, self._elo)
        return self._leagues[code]

    def apply(self, change: _Change) -> None:
        old = self._known.pop(change.fixture_id, None)
        if old is not None:
            for team in (old.home, old.away):
                del self._dates[team][old.fixture_id]
            if old.counts_for_form:
                self._league(old.league).remove(old.fixture_id)
        new = change.match
        if new is None:
            return
        self._known[new.fixture_id] = new
        for team in (new.home, new.away):
            self._dates.setdefault(team, {})[new.fixture_id] = new.kickoff
        if new.counts_for_form:
            self._league(new.league).add(new)

    def _recent(self, request: FeatureRequest, team: int) -> list[datetime]:
        """Kickoffs that can matter for rest and congestion."""
        dates = self._dates.get(team, {})
        if request.fixture_id in dates or any(
            kickoff >= request.cutoff for kickoff in dates.values()
        ):
            raise FeatureLeak(f"DQ05: fixture {request.fixture_id}")
        since = request.kickoff - timedelta(days=REST_LIMIT_DAYS)
        return sorted(k for k in dates.values() if k >= since)

    def snapshot(self, request: FeatureRequest) -> FeatureRow:
        league = self._league(request.league)
        league.refresh()
        if league.last is not None and league.last[0] >= request.cutoff:
            raise FeatureLeak(f"DQ05: fixture {request.fixture_id}")
        kickoff = request.kickoff
        values: dict[str, float | int | None] = {}
        dates = {}
        ratings = {}
        for side, team in (("home", request.home), ("away", request.away)):
            played = league.played.get(team, [])
            recent = self._recent(request, team)
            dates[side] = [_utc(k) for k in recent]
            ratings[side] = league.rating(team, request.season)
            side_values: dict[str, float | int | None] = {
                **_form(played, side == "home"),
                "matches_known": len(played),
                "elo": ratings[side],
                "rest_days": (
                    (kickoff - recent[-1]).total_seconds() / 86400 if recent else None
                ),
                "matches_14d": sum(k >= kickoff - CONGESTION for k in recent),
            }
            values |= {f"{side}_{name}": v for name, v in side_values.items()}
        values["elo_diff"] = ratings["home"] - ratings["away"]
        season = int(request.season)
        tuned = self._elo != PRE_MATCH_ELO
        input_hash = _sha(
            {
                **({"elo": [self._elo.k, self._elo.home_advantage]} if tuned else {}),
                "version": FEATURE_VERSION,
                "request": [
                    request.fixture_id,
                    request.home,
                    request.away,
                    request.league,
                    request.season,
                    _utc(kickoff),
                    _utc(request.cutoff),
                ],
                "results": league.digest,
                "team_dates": dates,
                "teams": [
                    sorted(league.teams(str(year))) for year in (season - 1, season)
                ],
            }
        )
        return FeatureRow(request.fixture_id, request.cutoff, input_hash, values)


def build_features(
    revisions: Iterable[ResultRevision],
    calendar: Calendar,
    requests: Iterable[FeatureRequest],
    *,
    elo: EloParameters = PRE_MATCH_ELO,
) -> list[FeatureRow]:
    """One row per request, in (cutoff, fixture) order."""
    changes = _changes(revisions)
    timeline = _Timeline(calendar, elo)
    rows = []
    applied = 0
    for request in sorted(requests, key=lambda r: (r.cutoff, r.fixture_id)):
        while applied < len(changes) and changes[applied].known_at <= request.cutoff:
            timeline.apply(changes[applied])
            applied += 1
        rows.append(timeline.snapshot(request))
    return rows
