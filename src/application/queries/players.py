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
from src.application.queries.player_teams import (
    CurrentTeam,
    PreviousTeam,
    SeenWith,
    current_team,
    previous_teams,
    season_in_progress,
)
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
    seen: tuple[SeenWith, ...]  # in team sheets, statistics or injury reports


@dataclass(frozen=True)
class PlayerItem:
    id: int
    name: str
    current_team: CurrentTeam | None
    previous_teams: tuple[PreviousTeam, ...]
    statistics_matches: int


def _item(row: PlayerRow, season: str) -> PlayerItem:
    current = current_team(row.seen, season)
    matches = frozenset[int]().union(*(seen.statistics for seen in row.seen))
    previous = previous_teams(row.seen, current)
    return PlayerItem(row.id, row.name, current, previous, len(matches))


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
    seen: tuple[SeenWith, ...]  # whatever the filters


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
    current_team: CurrentTeam | None
    previous_teams: tuple[PreviousTeam, ...]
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
    ) -> Page[PlayerItem]:
        search = normalise_name(search or "") or None
        bound = {"search": search}
        after = None if cursor is None else decode_cursor(cursor, _KIND, bound)
        rows, scope = self._queries.list_players(search, after, limit + 1)
        now = self._clock()
        found = page(
            rows,
            limit,
            lambda row: (row.sort_key, row.id),
            _KIND,
            bound,
            scope,
            now,
        )
        season = season_in_progress(now)
        items = tuple(_item(row, season) for row in found.items)
        return Page(
            items, found.next_cursor, found.as_of, found.source, found.freshness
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
        now = self._clock()
        current = current_team(found.seen, season_in_progress(now))
        return PlayerMetrics(
            found.player,
            current,
            previous_teams(found.seen, current),
            availability,
            len({row.fixture_id for row in found.rows}),
            Minutes(sum(known) if known else None, len(known)),
            tuple(
                _summary(code, rows, minutes) for code, rows in sorted(by_code.items())
            ),
            PlayerCoverage(found.fixtures_collected),
            found.scope.observed_at,
            found.scope.sources,
            freshness_of(found.scope, now),
        )
