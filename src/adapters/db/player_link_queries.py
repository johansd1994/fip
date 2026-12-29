"""What linking players needs from the database. Every statement is a SELECT."""

from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import Connection, text

from src.domain.fixtures import Stage
from src.domain.player_links import ExistingPlayer, StoredFixture, TeamSeason
from src.domain.providers import API_FOOTBALL, ELEVEN_FOOTY

# API-Football's certain absence; "Questionable" is a doubt and says nothing.
_CERTAIN_ABSENCE = "Missing Fixture"

_SIGHTINGS = " UNION ".join(
    "SELECT r.player_id, r.team_id, s.label "
    f"FROM silver.{view} r JOIN silver.fixtures f USING (fixture_id) "
    "JOIN silver.seasons s USING (season_id) WHERE r.provider = :provider"
    for view in (
        "current_injury_observations",
        "current_fixture_lineups",
        "current_player_statistics",
    )
)
# The current name first.
_NAMES = (
    "SELECT p.player_id, n.name FROM silver.players p "
    "JOIN silver.player_external_ids e USING (player_id) "
    "JOIN silver.player_names n USING (player_id) WHERE e.provider = :provider "
    "ORDER BY p.player_id, n.name <> p.name, n.name"
)
_ABSENCES = (
    "SELECT player_id, fixture_id FROM silver.current_injury_observations "
    "WHERE provider = :provider AND report_kind = :kind"
)
_FIXTURES = (
    "SELECT f.fixture_id, s.league_id, s.label, f.home_team_id, f.away_team_id, "
    "r.kickoff_at, r.stage FROM silver.fixtures f "
    "JOIN silver.seasons s USING (season_id) "
    "JOIN silver.current_fixture_revisions r USING (fixture_id) "
    "WHERE s.label = ANY(:seasons)"
)


@dataclass(frozen=True)
class SourceLinks:
    """What the dataset import already linked."""

    teams: dict[str, int]  # 11footy team id to ours
    leagues: dict[str, int]  # 11footy competition code to ours


def existing_players(connection: Connection) -> list[ExistingPlayer]:
    """API-Football players with every team and season they were seen in."""
    params = {"provider": API_FOOTBALL}
    names: dict[int, list[str]] = defaultdict(list)
    for player_id, name in connection.execute(text(_NAMES), params):
        names[player_id].append(name)
    teams: dict[int, set[TeamSeason]] = defaultdict(set)
    for player_id, team_id, season in connection.execute(text(_SIGHTINGS), params):
        teams[player_id].add((team_id, season))
    absences: dict[int, set[int]] = defaultdict(set)
    rows = connection.execute(text(_ABSENCES), params | {"kind": _CERTAIN_ABSENCE})
    for player_id, fixture_id in rows:
        absences[player_id].add(fixture_id)
    return [
        ExistingPlayer(
            player_id,
            tuple(found),
            frozenset(teams[player_id]),
            frozenset(absences[player_id]),
        )
        for player_id, found in names.items()
    ]


def stored_fixtures(
    connection: Connection, seasons: Collection[str]
) -> list[StoredFixture]:
    found = connection.execute(text(_FIXTURES), {"seasons": sorted(seasons)})
    return [
        StoredFixture(fixture, league, season, home, away, kickoff, Stage(stage))
        for fixture, league, season, home, away, kickoff, stage in found
    ]


def source_links(connection: Connection) -> SourceLinks:
    def linked(entity: str) -> dict[str, int]:
        found = connection.execute(
            text(
                f"SELECT external_id, {entity}_id FROM silver.{entity}_external_ids "
                "WHERE provider = :provider"
            ),
            {"provider": ELEVEN_FOOTY},
        )
        return {external: entity_id for external, entity_id in found}

    return SourceLinks(linked("team"), linked("league"))


def team_names(connection: Connection) -> dict[int, str]:
    found = connection.execute(text("SELECT team_id, name FROM silver.teams"))
    return {team_id: name for team_id, name in found}
