"""Team search and the metrics of one team from gold."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from enum import StrEnum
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
from src.application.queries.player_teams import (
    SeenWith,
    current_team,
    season_in_progress,
)
from src.domain.fixtures import normalise_name

_KIND = "teams"


@dataclass(frozen=True)
class TeamRow:
    id: int
    name: str
    sort_key: str


@dataclass(frozen=True)
class TeamFilters:
    search: str | None = None
    league_id: int | None = None
    season: str | None = None


@dataclass(frozen=True)
class MetricFilters:
    season: str | None = None
    start: datetime | None = None
    end: datetime | None = None


@dataclass(frozen=True)
class MatchMetrics:
    fixture_id: int
    kickoff_at: datetime
    league_id: int
    season: str
    opponent: Ref
    is_home: bool
    goals_for: int
    goals_against: int
    points: int
    shots: float | None
    xg: float | None
    xg_provider: str | None


@dataclass(frozen=True)
class TeamMatches:
    team: Ref
    rows: tuple[MatchMetrics, ...]  # ordered by kickoff
    scope: Scope  # every match of the team, with metrics or not
    metric_version: str


class TeamQueries(Protocol):
    def list_teams(
        self, filters: TeamFilters, after: Key | None, limit: int
    ) -> tuple[Sequence[TeamRow], Scope]:
        """Ordered by normalised name and id. filters.search is normalised."""
        ...

    def team_matches(
        self, team_id: int, filters: MetricFilters
    ) -> TeamMatches | None: ...

    def squad_sheets(self, team_id: int, season: str) -> "SquadSheets | None":
        """Everyone with a sheet for the team that season, and all they were
        seen with. None: unknown team."""
        ...


@dataclass(frozen=True)
class Average:
    value: float | None
    n: int


@dataclass(frozen=True)
class Kpis:
    matches: int
    wins: int | None
    draws: int | None
    losses: int | None
    points: int | None
    goals_for: int | None
    goals_against: int | None
    points_avg: Average
    goals_for_avg: Average
    goals_against_avg: Average
    shots_avg: Average
    xg_avg: Average


@dataclass(frozen=True)
class MetricCoverage:
    fixtures: int
    with_metrics: int
    with_shots: int
    with_xg: int


@dataclass(frozen=True)
class TeamMetrics:
    team: Ref
    metric_version: str
    kpis: Kpis
    series: tuple[MatchMetrics, ...]
    coverage: MetricCoverage
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


@dataclass(frozen=True)
class SquadCandidate:
    player: Ref
    sort_key: str
    position: str | None  # the provider's code, of the latest sheet that says it
    shirt_number: int | None
    seen: tuple[SeenWith, ...]


@dataclass(frozen=True)
class SquadSheets:
    team: Ref
    candidates: tuple[SquadCandidate, ...]
    scope: Scope  # the team's matches of the season


class Position(StrEnum):
    GOALKEEPER = "goalkeeper"
    DEFENDER = "defender"
    MIDFIELDER = "midfielder"
    FORWARD = "forward"


# Sheet codes of API-Football, 11footy and Open Matchday, without the side
# suffix. "Sub" and anything else say nothing about the position.
_POSITIONS = {
    "G": Position.GOALKEEPER,
    **dict.fromkeys(("D", "DL", "CD", "RB", "LB", "SW"), Position.DEFENDER),
    **dict.fromkeys(
        ("M", "DM", "CM", "AM", "RM", "LM", "RCM", "LCM"), Position.MIDFIELDER
    ),
    **dict.fromkeys(("F", "CF", "LF", "RF", "RCF", "LCF"), Position.FORWARD),
}
_ORDER = (*Position, None)


@dataclass(frozen=True)
class SquadPlayer:
    player: Ref
    position: Position | None
    shirt_number: int | None
    last_sheet_at: datetime
    statistics_matches: int
    minutes: float | None


@dataclass(frozen=True)
class TeamSquad:
    team: Ref
    season: str
    items: tuple[SquadPlayer, ...]
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


def average(values: Sequence[float | None]) -> Average:
    """Only over what is known: a missing value is not a zero."""
    known = [value for value in values if value is not None]
    return Average(sum(known) / len(known) if known else None, len(known))


def kpis(rows: Sequence[MatchMetrics]) -> Kpis:
    def total(values: Sequence[int]) -> int | None:
        return sum(values) if rows else None

    return Kpis(
        len(rows),
        total([row.points == 3 for row in rows]),
        total([row.points == 1 for row in rows]),
        total([row.points == 0 for row in rows]),
        total([row.points for row in rows]),
        total([row.goals_for for row in rows]),
        total([row.goals_against for row in rows]),
        average([row.points for row in rows]),
        average([row.goals_for for row in rows]),
        average([row.goals_against for row in rows]),
        average([row.shots for row in rows]),
        average([row.xg for row in rows]),
    )


class ListTeams:
    def __init__(self, queries: TeamQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(
        self, filters: TeamFilters, cursor: str | None, limit: int
    ) -> Page[TeamRow]:
        search = normalise_name(filters.search or "") or None
        filters = replace(filters, search=search)
        bound = asdict(filters)
        after = None if cursor is None else decode_cursor(cursor, _KIND, bound)
        rows, scope = self._queries.list_teams(filters, after, limit + 1)
        return page(
            rows,
            limit,
            lambda row: (row.sort_key, row.id),
            _KIND,
            bound,
            scope,
            self._clock(),
        )


class GetTeamSquad:
    def __init__(self, queries: TeamQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self, team_id: int) -> TeamSquad:
        now = self._clock()
        season = season_in_progress(now)
        found = self._queries.squad_sheets(team_id, season)
        if found is None:
            raise ResourceNotFound
        players = []
        for candidate in found.candidates:
            current = current_team(candidate.seen, season)
            if current is None or current.id != team_id:
                continue  # left for another team
            mine = next(
                row
                for row in candidate.seen
                if row.team.id == team_id and row.season == season
            )
            code = (candidate.position or "").partition("-")[0]
            players.append(
                (
                    candidate.sort_key,
                    SquadPlayer(
                        candidate.player,
                        _POSITIONS.get(code),
                        candidate.shirt_number,
                        current.last_sheet_at,
                        len(mine.statistics),
                        mine.minutes,
                    ),
                )
            )
        players.sort(
            key=lambda row: (_ORDER.index(row[1].position), row[0], row[1].player.id)
        )
        return TeamSquad(
            found.team,
            season,
            tuple(player for _, player in players),
            found.scope.observed_at,
            found.scope.sources,
            freshness_of(found.scope, now),
        )


class GetTeamMetrics:
    def __init__(self, queries: TeamQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self, team_id: int, filters: MetricFilters) -> TeamMetrics:
        found = self._queries.team_matches(team_id, filters)
        if found is None:
            raise ResourceNotFound
        rows = found.rows
        coverage = MetricCoverage(
            found.scope.matches,
            len(rows),
            sum(row.shots is not None for row in rows),
            sum(row.xg is not None for row in rows),
        )
        return TeamMetrics(
            found.team,
            found.metric_version,
            kpis(rows),
            rows,
            coverage,
            found.scope.observed_at,
            found.scope.sources,
            freshness_of(found.scope, self._clock()),
        )
