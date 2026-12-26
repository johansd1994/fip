"""Calendar and detail of one match."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Protocol

from src.application.errors import InvalidCursor, ResourceNotFound
from src.application.queries.common import (
    CLOSED_STATUSES,
    Clock,
    Freshness,
    Key,
    Page,
    Scope,
    decode_cursor,
    freshness_of,
    page,
)

_KIND = "fixtures"


@dataclass(frozen=True)
class Ref:
    id: int
    name: str


@dataclass(frozen=True)
class ScorePair:
    home: int
    away: int


@dataclass(frozen=True)
class Venue:
    name: str
    city: str | None


@dataclass(frozen=True)
class FixtureRow:
    id: int
    kickoff_at: datetime
    status: str
    round: str
    stage: str
    league: Ref
    season: str
    home: Ref
    away: Ref
    score: ScorePair | None  # the 90-minute result
    observed_at: datetime


@dataclass(frozen=True)
class FixtureFilters:
    start: datetime | None = None
    end: datetime | None = None
    league_id: int | None = None
    season: str | None = None
    team_id: int | None = None
    status: str | None = None


@dataclass(frozen=True)
class Revision:
    revision_no: int
    kickoff_at: datetime
    status: str
    round: str
    stage: str
    venue: Venue | None
    score: ScorePair | None
    extra_time: ScorePair | None
    penalties: ScorePair | None
    observed_at: datetime
    available_at: datetime
    source: str


@dataclass(frozen=True)
class FixtureRecord:
    id: int
    league: Ref
    season: str
    home: Ref
    away: Ref
    revision: Revision | None  # None: nothing stored by the requested instant


@dataclass(frozen=True)
class FixtureDetail:
    id: int
    league: Ref
    season: str
    home: Ref
    away: Ref
    revision: Revision | None
    unavailable_reason: str | None
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


class FixtureQueries(Protocol):
    def list_fixtures(
        self, filters: FixtureFilters, after: tuple[datetime, int] | None, limit: int
    ) -> tuple[Sequence[FixtureRow], Scope]:
        """Ordered by kickoff and id. The scope covers every filtered match."""
        ...

    def fixture(
        self, fixture_id: int, as_of: datetime | None
    ) -> FixtureRecord | None: ...


def _position(key: Key) -> tuple[datetime, int]:
    try:
        kickoff = datetime.fromisoformat(key[0])
    except ValueError:
        raise InvalidCursor from None
    if kickoff.tzinfo is None:
        raise InvalidCursor
    return kickoff, key[1]


class ListFixtures:
    def __init__(self, queries: FixtureQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(
        self, filters: FixtureFilters, cursor: str | None, limit: int
    ) -> Page[FixtureRow]:
        bound = asdict(filters)
        after = None
        if cursor is not None:
            after = _position(decode_cursor(cursor, _KIND, bound))
        rows, scope = self._queries.list_fixtures(filters, after, limit + 1)
        return page(
            rows,
            limit,
            lambda row: (row.kickoff_at.isoformat(), row.id),
            _KIND,
            bound,
            scope,
            self._clock(),
        )


def _scope_of(revision: Revision | None) -> Scope:
    if revision is None:
        return Scope(0, 0, None, None, ())
    is_open = revision.status not in CLOSED_STATUSES
    return Scope(
        1,
        int(is_open),
        revision.kickoff_at if is_open else None,
        revision.observed_at,
        (revision.source,),
    )


class GetFixture:
    def __init__(self, queries: FixtureQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self, fixture_id: int, as_of: datetime | None) -> FixtureDetail:
        found = self._queries.fixture(fixture_id, as_of)
        if found is None:
            raise ResourceNotFound
        scope = _scope_of(found.revision)
        reason = None
        if found.revision is None:
            reason = "no_revision_as_of" if as_of else "no_revision"
        return FixtureDetail(
            found.id,
            found.league,
            found.season,
            found.home,
            found.away,
            found.revision,
            reason,
            as_of,
            scope.sources,
            freshness_of(scope, self._clock()),
        )
