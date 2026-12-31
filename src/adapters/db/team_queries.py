"""Team search from silver and team metrics from gold."""

from collections.abc import Sequence
from dataclasses import asdict, replace
from decimal import Decimal

from sqlalchemy import Engine, RowMapping, text

from src.adapters.db.player_teams import chosen, seen_with
from src.adapters.db.query_scope import read_scope
from src.adapters.db.read_engine import snapshot
from src.analytics.cohort import METRIC_VERSION
from src.application.queries.common import Key, Scope
from src.application.queries.fixtures import Ref
from src.application.queries.teams import (
    MatchMetrics,
    MetricFilters,
    SquadCandidate,
    SquadSheets,
    TeamFilters,
    TeamMatches,
    TeamRow,
)
from src.domain.fixtures import FINISHED_STATUSES

_IN_COMPETITION = """
    (CAST(:league_id AS bigint) IS NULL OR s.league_id = :league_id)
    AND (CAST(:season AS text) IS NULL OR s.label = :season)
"""

_FOUND = """
    SELECT o.team_id FROM silver.team_names o
    WHERE position(:search IN o.normalized_name) > 0
"""

# The matches of the teams found, not of the whole competition.
_SCOPE = f"""
    {_IN_COMPETITION}
    AND (CAST(:search AS text) IS NULL
        OR f.home_team_id IN ({_FOUND}) OR f.away_team_id IN ({_FOUND}))
"""

# The sort key is the stored normalised form of the current name. position()
# rather than LIKE, so that % and _ are ordinary characters.
_TEAMS = f"""
SELECT t.team_id, t.name, n.normalized_name AS sort_key
FROM silver.teams t
JOIN silver.team_names n ON n.team_id = t.team_id AND n.name = t.name
WHERE (CAST(:search AS text) IS NULL OR t.team_id IN ({_FOUND}))
    AND ((CAST(:league_id AS bigint) IS NULL AND CAST(:season AS text) IS NULL)
        OR EXISTS (
            SELECT 1 FROM silver.fixtures f
            JOIN silver.seasons s ON s.season_id = f.season_id
            WHERE t.team_id IN (f.home_team_id, f.away_team_id)
                AND {_IN_COMPETITION}))
    AND (CAST(:after_name AS text) IS NULL
        OR (n.normalized_name COLLATE "C", t.team_id) > (:after_name, :after_id))
ORDER BY n.normalized_name COLLATE "C", t.team_id
LIMIT :limit
"""

_OF_TEAM = """
    :team_id IN (f.home_team_id, f.away_team_id)
    AND (CAST(:season AS text) IS NULL OR s.label = :season)
    AND (CAST(:start AS timestamptz) IS NULL OR r.kickoff_at >= :start)
    AND (CAST(:end AS timestamptz) IS NULL OR r.kickoff_at <= :end)
"""

# Finished matches whose gold row is missing or was built from another revision.
_OUTDATED = """
    count(*) FILTER (WHERE r.status = ANY(:finished) AND NOT EXISTS (
        SELECT 1 FROM gold.team_match_metrics g
        WHERE g.fixture_id = f.fixture_id AND g.team_id = :team_id
            AND g.metric_version = :version AND g.revision_no = r.revision_no))
"""

_METRICS = f"""
SELECT g.fixture_id, r.kickoff_at, s.league_id, s.label AS season,
    o.team_id AS opponent_id, o.name AS opponent, g.is_home, g.goals_for,
    g.goals_against, g.points, g.shots, g.xg, g.xg_provider
FROM gold.team_match_metrics g
JOIN silver.fixtures f ON f.fixture_id = g.fixture_id
JOIN silver.seasons s ON s.season_id = f.season_id
JOIN silver.current_fixture_revisions r ON r.fixture_id = g.fixture_id
JOIN silver.teams o ON o.team_id =
    CASE WHEN g.is_home THEN f.away_team_id ELSE f.home_team_id END
WHERE g.team_id = :team_id AND g.metric_version = :version AND {_OF_TEAM}
    AND r.status = ANY(:finished)
ORDER BY r.kickoff_at, g.fixture_id
"""


_OF_SEASON = """
    :team_id IN (f.home_team_id, f.away_team_id) AND s.label = :season
"""

_TEAM_NAME = "SELECT name FROM silver.teams WHERE team_id = :team_id"

# Everyone with a sheet for the team in the season, whether or not they are
# still there. "Sub" says that someone started on the bench, not a position.
_SQUAD = f"""
WITH matches AS MATERIALIZED (
    SELECT f.fixture_id, r.kickoff_at
    FROM silver.fixtures f
    JOIN silver.seasons s ON s.season_id = f.season_id
    JOIN silver.current_fixture_revisions r ON r.fixture_id = f.fixture_id
    WHERE {_OF_SEASON}
), chosen AS MATERIALIZED ({chosen("SELECT fixture_id FROM matches")}), sheets AS MATERIALIZED (
    SELECT player_id, fixture_id, snapshot_id, position, shirt_number
    FROM silver.fixture_lineups
    WHERE team_id = :team_id
        AND fixture_id = ANY(ARRAY(SELECT fixture_id FROM matches))
)
SELECT p.player_id, p.name, n.normalized_name AS sort_key,
    (array_agg(l.position ORDER BY m.kickoff_at DESC, m.fixture_id DESC)
        FILTER (WHERE l.position <> 'Sub'))[1] AS position,
    (array_agg(l.shirt_number ORDER BY m.kickoff_at DESC, m.fixture_id DESC)
        FILTER (WHERE l.shirt_number IS NOT NULL))[1] AS shirt_number,
    array_agg(DISTINCT c.provider) AS providers
FROM sheets l
JOIN chosen c USING (snapshot_id, fixture_id)
JOIN matches m USING (fixture_id)
JOIN silver.players p ON p.player_id = l.player_id
JOIN silver.player_names n ON n.player_id = p.player_id AND n.name = p.name
GROUP BY p.player_id, p.name, n.normalized_name
"""


def number(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _match(row: RowMapping) -> MatchMetrics:
    return MatchMetrics(
        row["fixture_id"],
        row["kickoff_at"],
        row["league_id"],
        row["season"],
        Ref(row["opponent_id"], row["opponent"]),
        row["is_home"],
        row["goals_for"],
        row["goals_against"],
        row["points"],
        number(row["shots"]),
        number(row["xg"]),
        row["xg_provider"],
    )


class PostgresTeamQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_teams(
        self, filters: TeamFilters, after: Key | None, limit: int
    ) -> tuple[Sequence[TeamRow], Scope]:
        params = asdict(filters)
        name, team_id = after or (None, None)
        keyset = {"after_name": name, "after_id": team_id, "limit": limit}
        with snapshot(self._engine) as connection:
            found = connection.execute(text(_TEAMS), params | keyset).all()
            scope = read_scope(connection, _SCOPE, params)
        return [TeamRow(*row) for row in found], scope

    def team_matches(self, team_id: int, filters: MetricFilters) -> TeamMatches | None:
        params = asdict(filters) | {
            "team_id": team_id,
            "version": METRIC_VERSION,
            "finished": sorted(FINISHED_STATUSES),
        }
        with snapshot(self._engine) as connection:
            name = connection.execute(text(_TEAM_NAME), params).scalar()
            if name is None:
                return None
            found = connection.execute(text(_METRICS), params).mappings().all()
            scope = read_scope(connection, _OF_TEAM, params, _OUTDATED)
        return TeamMatches(
            Ref(team_id, name),
            tuple(_match(row) for row in found),
            scope,
            METRIC_VERSION,
        )

    def squad_sheets(self, team_id: int, season: str) -> SquadSheets | None:
        params = {"team_id": team_id, "season": season}
        with snapshot(self._engine) as connection:
            name = connection.execute(text(_TEAM_NAME), params).scalar()
            if name is None:
                return None
            found = connection.execute(text(_SQUAD), params).all()
            seen = seen_with(connection, [row.player_id for row in found])
            scope = read_scope(connection, _OF_SEASON, params)
        # A match and its sheet may come from different providers.
        sources = {*scope.sources, *(p for row in found for p in row.providers)}
        return SquadSheets(
            Ref(team_id, name),
            tuple(
                SquadCandidate(
                    Ref(row.player_id, row.name),
                    row.sort_key,
                    row.position,
                    row.shirt_number,
                    seen.get(row.player_id, ()),
                )
                for row in found
            ),
            replace(scope, sources=tuple(sorted(sources))),
        )
