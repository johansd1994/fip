"""Player search, and what one player did where statistics were collected."""

from collections.abc import Sequence
from dataclasses import dataclass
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
from src.application.queries.match_detail import Availability
from src.application.queries.teams import Average, MetricFilters, average
from src.domain.fixtures import normalise_name

_KIND = "players"
_MINUTES = "games.minutes"
# Ratings, percentages and codes of unknown meaning do not add up.
_ADDITIVE = ("count", "flag")


@dataclass(frozen=True)
class PlayerRow:
    """What tells two players of the same name apart, and what there is to see."""

    id: int
    name: str
    sort_key: str
    teams: tuple[Ref, ...]  # seen in statistics, lineups or injury reports
    statistics_matches: int


class PlayerSearchQueries(Protocol):
    def list_players(
        self, search: str | None, after: Key | None, limit: int
    ) -> tuple[Sequence[PlayerRow], Scope]:
        """Ordered by normalised name and id. search is normalised."""
        ...


@dataclass(frozen=True)
class PlayerStat:
    fixture_id: int
    code: str
    value: float | None
    unit: str


@dataclass(frozen=True)
class PlayerStats:
    player: Ref
    rows: tuple[PlayerStat, ...]
    fixtures_collected: int  # matches of the filters with player statistics
    scope: Scope  # matches of the filters with this player


class PlayerQueries(Protocol):
    def player_matches(
        self, player_id: int, filters: MetricFilters
    ) -> PlayerStats | None:
        """None: unknown player."""
        ...


@dataclass(frozen=True)
class Minutes:
    total: float | None
    n: int


@dataclass(frozen=True)
class Per90:
    value: float | None
    n: int
    minutes: float | None


@dataclass(frozen=True)
class StatSummary:
    code: str
    unit: str
    total: float | None
    average: Average
    per90: Per90 | None  # only for counts


@dataclass(frozen=True)
class PlayerCoverage:
    fixtures_collected: int


@dataclass(frozen=True)
class PlayerMetrics:
    player: Ref
    availability: Availability
    matches: int
    minutes: Minutes
    statistics: tuple[StatSummary, ...]
    coverage: PlayerCoverage
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


def _per90(rows: Sequence[PlayerStat], minutes: dict[int, float | None]) -> Per90:
    """Only matches with the value and minutes above zero."""
    pairs = [
        (row.value, played)
        for row in rows
        if row.value is not None and (played := minutes.get(row.fixture_id))
    ]
    if not pairs:
        return Per90(None, 0, None)
    played = sum(m for _, m in pairs)
    return Per90(sum(v for v, _ in pairs) / played * 90, len(pairs), played)


def _summary(
    code: str, rows: Sequence[PlayerStat], minutes: dict[int, float | None]
) -> StatSummary:
    unit = rows[0].unit
    known = [row.value for row in rows if row.value is not None]
    total = sum(known) if known and unit in _ADDITIVE else None
    per90 = _per90(rows, minutes) if unit == "count" else None
    return StatSummary(code, unit, total, average([r.value for r in rows]), per90)


class ListPlayers:
    def __init__(self, queries: PlayerSearchQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(
        self, search: str | None, cursor: str | None, limit: int
    ) -> Page[PlayerRow]:
        search = normalise_name(search or "") or None
        bound = {"search": search}
        after = None if cursor is None else decode_cursor(cursor, _KIND, bound)
        rows, scope = self._queries.list_players(search, after, limit + 1)
        return page(
            rows,
            limit,
            lambda row: (row.sort_key, row.id),
            _KIND,
            bound,
            scope,
            self._clock(),
        )


class GetPlayerMetrics:
    def __init__(self, queries: PlayerQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self, player_id: int, filters: MetricFilters) -> PlayerMetrics:
        found = self._queries.player_matches(player_id, filters)
        if found is None:
            raise ResourceNotFound
        by_code: dict[str, list[PlayerStat]] = {}
        for row in found.rows:
            by_code.setdefault(row.code, []).append(row)
        played = by_code.pop(_MINUTES, [])
        minutes = {row.fixture_id: row.value for row in played}
        known = [value for value in minutes.values() if value is not None]
        if found.rows:
            availability = Availability.AVAILABLE
        elif found.fixtures_collected:
            availability = Availability.EMPTY
        else:
            availability = Availability.NOT_COLLECTED
        return PlayerMetrics(
            found.player,
            availability,
            len({row.fixture_id for row in found.rows}),
            Minutes(sum(known) if known else None, len(known)),
            tuple(
                _summary(code, rows, minutes) for code, rows in sorted(by_code.items())
            ),
            PlayerCoverage(found.fixtures_collected),
            found.scope.observed_at,
            found.scope.sources,
            freshness_of(found.scope, self._clock()),
        )
