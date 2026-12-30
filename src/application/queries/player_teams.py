"""Which team a player is in now, and which others they were seen with.

The rule is in docs/data/07-season-import.md: the current team is that of the
latest team sheet of the season in progress. Injury reports never define it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from src.application.queries.fixtures import Ref
from src.domain.upcoming import season_of


@dataclass(frozen=True)
class SeenWith:
    """What is stored about one player with one team in one season."""

    team: Ref
    season: str
    # Kickoff and match id of the latest team sheet; None without one.
    last_sheet: tuple[datetime, int] | None = None
    statistics: frozenset[int] = frozenset()  # matches with statistics
    minutes: float | None = None  # the known ones


@dataclass(frozen=True)
class CurrentTeam:
    id: int
    name: str
    last_sheet_at: datetime


@dataclass(frozen=True)
class PreviousTeam:
    id: int
    name: str
    seasons: tuple[str, ...]  # latest first


def season_in_progress(now: datetime) -> str:
    """From July 1 in Bogota, as in the web. Until the new season has sheets,
    nobody has a current team."""
    return str(season_of(now))


def current_team(seen: Sequence[SeenWith], season: str) -> CurrentTeam | None:
    """Ties on the kickoff go to the higher match id, then the lower team id."""
    sheets = [
        (*row.last_sheet, -row.team.id, row.team.name)
        for row in seen
        if row.season == season and row.last_sheet
    ]
    if not sheets:
        return None
    kickoff, _, team_id, name = max(sheets)
    return CurrentTeam(-team_id, name, kickoff)


def previous_teams(
    seen: Sequence[SeenWith], current: CurrentTeam | None
) -> tuple[PreviousTeam, ...]:
    """Every other team, the latest season first."""
    seasons: dict[Ref, set[str]] = {}
    for row in seen:
        if current is None or row.team.id != current.id:
            seasons.setdefault(row.team, set()).add(row.season)
    teams = [
        PreviousTeam(team.id, team.name, tuple(sorted(found, reverse=True)))
        for team, found in seasons.items()
    ]
    teams.sort(key=lambda team: (team.name, team.id))
    teams.sort(key=lambda team: team.seasons[0], reverse=True)
    return tuple(teams)
