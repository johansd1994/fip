"""Competitions with what each season really holds."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Protocol

from src.application.queries.common import (
    Clock,
    Key,
    Page,
    Scope,
    decode_cursor,
    page,
)
from src.application.queries.fixtures import Ref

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
