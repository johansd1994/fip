"""Competitions: what each season really holds and their indicators."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Protocol

from src.application.errors import ResourceNotFound
from src.application.queries.common import (
    Clock,
    Freshness,
    Key,
    Page,
    Scope,
    decode_cursor,
    freshness_of,
    page,
)
from src.application.queries.fixtures import Ref
from src.application.queries.teams import (
    Average,
    MetricCoverage,
    MetricFilters,
    average,
)

_KIND = "leagues"
_COVERAGE = "coverage"


@dataclass(frozen=True)
class CoverageCount:
    covered: int
    total: int
    observed_at: datetime
    provider: str


@dataclass(frozen=True)
class SeasonCoverage:
    season: str
    fixtures: int
    first_kickoff_at: datetime | None
    last_kickoff_at: datetime | None
    last_result_at: datetime | None  # latest finished match, never a scheduled one
    coverage: Mapping[str, CoverageCount | None]  # None: unknown, never zero


@dataclass(frozen=True)
class LeagueRow:
    id: int
    name: str
    country: str | None
    sort_key: str
    seasons: tuple[SeasonCoverage, ...]


@dataclass(frozen=True)
class LeagueFilters:
    season: str | None = None
    provider: str | None = None


@dataclass(frozen=True)
class CoverageRow:
    season_id: int
    league: Ref
    season: str
    fixtures: int
    coverage: Mapping[str, CoverageCount | None]  # None: unknown, never zero


@dataclass(frozen=True)
class CoverageFilters:
    league_id: int | None = None
    season: str | None = None


@dataclass(frozen=True)
class LeagueMatch:
    """One finished match at 90 minutes. Shots and xG add both sides and are
    None when either side lacks them: half a total is not a total."""

    home_goals: int
    away_goals: int
    shots: float | None
    xg: float | None


@dataclass(frozen=True)
class LeagueMatches:
    league: Ref
    rows: tuple[LeagueMatch, ...]
    scope: Scope  # every match of the league, with metrics or not
    metric_version: str


@dataclass(frozen=True)
class LeagueKpis:
    matches: int
    home_wins: int | None
    draws: int | None
    away_wins: int | None
    goals: int | None
    goals_avg: Average
    home_goals_avg: Average
    away_goals_avg: Average
    shots_avg: Average
    xg_avg: Average


@dataclass(frozen=True)
class LeagueMetrics:
    league: Ref
    metric_version: str
    kpis: LeagueKpis
    coverage: MetricCoverage
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


def league_kpis(rows: Sequence[LeagueMatch]) -> LeagueKpis:
    def total(values: Sequence[int]) -> int | None:
        return sum(values) if rows else None

    goals = [row.home_goals + row.away_goals for row in rows]
    return LeagueKpis(
        len(rows),
        total([row.home_goals > row.away_goals for row in rows]),
        total([row.home_goals == row.away_goals for row in rows]),
        total([row.home_goals < row.away_goals for row in rows]),
        total(goals),
        average(goals),
        average([row.home_goals for row in rows]),
        average([row.away_goals for row in rows]),
        average([row.shots for row in rows]),
        average([row.xg for row in rows]),
    )


class LeagueQueries(Protocol):
    def list_leagues(
        self, filters: LeagueFilters, after: Key | None, limit: int
    ) -> tuple[Sequence[LeagueRow], Scope]:
        """Ordered by normalised name and id."""
        ...

    def list_coverage(
        self, filters: CoverageFilters, after: int | None, limit: int
    ) -> tuple[Sequence[CoverageRow], Scope]:
        """Ordered by season id."""
        ...

    def league_matches(
        self, league_id: int, filters: MetricFilters
    ) -> LeagueMatches | None: ...


class ListLeagues:
    def __init__(self, queries: LeagueQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(
        self, filters: LeagueFilters, cursor: str | None, limit: int
    ) -> Page[LeagueRow]:
        bound = asdict(filters)
        after = None if cursor is None else decode_cursor(cursor, _KIND, bound)
        rows, scope = self._queries.list_leagues(filters, after, limit + 1)
        return page(
            rows,
            limit,
            lambda row: (row.sort_key, row.id),
            _KIND,
            bound,
            scope,
            self._clock(),
        )


class ListCoverage:
    def __init__(self, queries: LeagueQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(
        self, filters: CoverageFilters, cursor: str | None, limit: int
    ) -> Page[CoverageRow]:
        bound = asdict(filters)
        after = None
        if cursor is not None:
            after = decode_cursor(cursor, _COVERAGE, bound)[1]
        rows, scope = self._queries.list_coverage(filters, after, limit + 1)
        return page(
            rows,
            limit,
            lambda row: ("", row.season_id),
            _COVERAGE,
            bound,
            scope,
            self._clock(),
        )


class GetLeagueMetrics:
    def __init__(self, queries: LeagueQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self, league_id: int, filters: MetricFilters) -> LeagueMetrics:
        found = self._queries.league_matches(league_id, filters)
        if found is None:
            raise ResourceNotFound
        rows = found.rows
        coverage = MetricCoverage(
            found.scope.matches,
            len(rows),
            sum(row.shots is not None for row in rows),
            sum(row.xg is not None for row in rows),
        )
        return LeagueMetrics(
            found.league,
            found.metric_version,
            league_kpis(rows),
            coverage,
            found.scope.observed_at,
            found.scope.sources,
            freshness_of(found.scope, self._clock()),
        )
