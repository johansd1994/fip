"""Competitions, their seasons and metadata.coverage."""

from collections.abc import Sequence
from dataclasses import asdict, replace

from sqlalchemy import Connection, Engine, text

from src.adapters.db.query_scope import read_scope
from src.adapters.db.read_engine import snapshot
from src.adapters.db.team_queries import number
from src.analytics.cohort import METRIC_VERSION
from src.application.queries.common import Key, Scope
from src.application.queries.fixtures import Ref
from src.application.queries.leagues import (
    CoverageCount,
    CoverageFilters,
    CoverageRow,
    LeagueFilters,
    LeagueMatch,
    LeagueMatches,
    LeagueRow,
    SeasonCoverage,
)
from src.application.queries.teams import MetricFilters
from src.domain.fixtures import FINISHED_STATUSES
from src.domain.match_detail import SnapshotKind

_HAS_PROVIDER = """
    (CAST(:provider AS text) IS NULL OR EXISTS (
        SELECT 1 FROM silver.league_external_ids e
        WHERE e.league_id = s.league_id AND e.provider = :provider))
"""
_SEASON = "(CAST(:season AS text) IS NULL OR s.label = :season)"
_MATCHES = f"{_SEASON} AND {_HAS_PROVIDER}"

_LEAGUES = f"""
SELECT l.league_id, l.name, l.country, l.normalized_name
FROM silver.leagues l
WHERE EXISTS (
        SELECT 1 FROM silver.seasons s
        WHERE s.league_id = l.league_id AND {_MATCHES})
    AND (CAST(:after_name AS text) IS NULL
        OR (l.normalized_name COLLATE "C", l.league_id) > (:after_name, :after_id))
ORDER BY l.normalized_name COLLATE "C", l.league_id
LIMIT :limit
"""

_SEASONS = f"""
SELECT s.season_id, s.league_id, s.label, count(f.fixture_id) AS fixtures,
    min(r.kickoff_at) AS first_kickoff_at, max(r.kickoff_at) AS last_kickoff_at,
    max(r.kickoff_at) FILTER (WHERE r.status = ANY(:finished)) AS last_result_at
FROM silver.seasons s
LEFT JOIN silver.fixtures f ON f.season_id = s.season_id
LEFT JOIN silver.current_fixture_revisions r ON r.fixture_id = f.fixture_id
WHERE s.league_id = ANY(:league_ids) AND {_SEASON}
GROUP BY s.season_id, s.league_id, s.label
ORDER BY s.label
"""

_COVERAGE = """
SELECT DISTINCT ON (season_id, capability)
    season_id, capability, fixtures_covered, fixtures_total, observed_at, provider
FROM metadata.coverage
WHERE season_id = ANY(:season_ids)
    AND (CAST(:provider AS text) IS NULL OR provider = :provider)
ORDER BY season_id, capability, observed_at DESC, provider
"""


# Sheets and statistics may come from several providers, one per match: the
# season's total is theirs together, named after the latest collection.
_PREFERRED = """
SELECT f.season_id, c.kind, count(*)
FROM silver.preferred_fixture_detail p
JOIN silver.current_snapshots c USING (fixture_id, provider)
JOIN silver.fixtures f USING (fixture_id)
WHERE c.kind IN ('lineups', 'players') AND f.season_id = ANY(:season_ids)
GROUP BY f.season_id, c.kind
"""


_OF_LEAGUE = f"""
    (CAST(:league_id AS bigint) IS NULL OR s.league_id = :league_id)
    AND {_SEASON}
"""

_LEAGUE_SEASONS = f"""
SELECT s.season_id, l.league_id, l.name, s.label,
    (SELECT count(*) FROM silver.fixtures f WHERE f.season_id = s.season_id)
FROM silver.seasons s
JOIN silver.leagues l ON l.league_id = s.league_id
WHERE {_OF_LEAGUE} AND (CAST(:after AS bigint) IS NULL OR s.season_id > :after)
ORDER BY s.season_id
LIMIT :limit
"""


_IN_LEAGUE = """
    s.league_id = :league_id
    AND (CAST(:season AS text) IS NULL OR s.label = :season)
    AND (CAST(:start AS timestamptz) IS NULL OR r.kickoff_at >= :start)
    AND (CAST(:end AS timestamptz) IS NULL OR r.kickoff_at <= :end)
"""

# A finished match needs both of its gold rows, built from the current revision.
_OUTDATED = """
    count(*) FILTER (WHERE r.status = ANY(:finished) AND 2 > (
        SELECT count(*) FROM gold.team_match_metrics g
        WHERE g.fixture_id = f.fixture_id AND g.metric_version = :version
            AND g.revision_no = r.revision_no))
"""

# One row per match: the home side joined to the away side.
_LEAGUE_MATCHES = f"""
SELECT h.goals_for, a.goals_for, h.shots + a.shots, h.xg + a.xg
FROM gold.team_match_metrics h
JOIN gold.team_match_metrics a ON a.fixture_id = h.fixture_id
    AND a.metric_version = h.metric_version AND NOT a.is_home
JOIN silver.fixtures f ON f.fixture_id = h.fixture_id
JOIN silver.seasons s ON s.season_id = f.season_id
JOIN silver.current_fixture_revisions r ON r.fixture_id = h.fixture_id
WHERE h.is_home AND h.metric_version = :version AND {_IN_LEAGUE}
    AND r.status = ANY(:finished)
ORDER BY r.kickoff_at, h.fixture_id
"""


def _coverage(
    connection: Connection, season_ids: list[int], provider: str | None
) -> dict[tuple[int, str], CoverageCount]:
    found = connection.execute(
        text(_COVERAGE), {"season_ids": season_ids, "provider": provider}
    )
    counts = {
        (season_id, capability): CoverageCount(covered, total, observed_at, source)
        for season_id, capability, covered, total, observed_at, source in found
    }
    if provider is None:
        together = connection.execute(text(_PREFERRED), {"season_ids": season_ids})
        for season_id, capability, covered in together:
            if (stored := counts.get((season_id, capability))) is not None:
                counts[season_id, capability] = replace(stored, covered=covered)
    return counts


def _capabilities(
    coverage: dict[tuple[int, str], CoverageCount], season_id: int
) -> dict[str, CoverageCount | None]:
    # A capability never collected has no row: unknown, not zero.
    return {kind.value: coverage.get((season_id, kind.value)) for kind in SnapshotKind}


def _seasons(
    connection: Connection, league_ids: list[int], filters: LeagueFilters
) -> dict[int, list[SeasonCoverage]]:
    params = {
        "league_ids": league_ids,
        "season": filters.season,
        "finished": sorted(FINISHED_STATUSES),
    }
    seasons = connection.execute(text(_SEASONS), params).all()
    coverage = _coverage(connection, [s.season_id for s in seasons], filters.provider)
    by_league: dict[int, list[SeasonCoverage]] = {}
    for season in seasons:
        by_league.setdefault(season.league_id, []).append(
            SeasonCoverage(
                season.label,
                season.fixtures,
                season.first_kickoff_at,
                season.last_kickoff_at,
                season.last_result_at,
                _capabilities(coverage, season.season_id),
            )
        )
    return by_league


class PostgresLeagueQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_leagues(
        self, filters: LeagueFilters, after: Key | None, limit: int
    ) -> tuple[Sequence[LeagueRow], Scope]:
        params = asdict(filters)
        name, league_id = after or (None, None)
        keyset = {"after_name": name, "after_id": league_id, "limit": limit}
        with snapshot(self._engine) as connection:
            leagues = connection.execute(text(_LEAGUES), params | keyset).all()
            ids = [league.league_id for league in leagues]
            seasons = _seasons(connection, ids, filters)
            scope = read_scope(connection, _MATCHES, params)
        rows = [
            LeagueRow(
                league.league_id,
                league.name,
                league.country,
                league.normalized_name,
                tuple(seasons.get(league.league_id, ())),
            )
            for league in leagues
        ]
        return rows, scope

    def list_coverage(
        self, filters: CoverageFilters, after: int | None, limit: int
    ) -> tuple[Sequence[CoverageRow], Scope]:
        params = asdict(filters)
        keyset = {"after": after, "limit": limit}
        with snapshot(self._engine) as connection:
            found = connection.execute(text(_LEAGUE_SEASONS), params | keyset).all()
            coverage = _coverage(connection, [row.season_id for row in found], None)
            scope = read_scope(connection, _OF_LEAGUE, params)
        return [
            CoverageRow(
                season_id,
                Ref(league_id, name),
                label,
                fixtures,
                _capabilities(coverage, season_id),
            )
            for season_id, league_id, name, label, fixtures in found
        ], scope

    def league_matches(
        self, league_id: int, filters: MetricFilters
    ) -> LeagueMatches | None:
        params = asdict(filters) | {
            "league_id": league_id,
            "version": METRIC_VERSION,
            "finished": sorted(FINISHED_STATUSES),
        }
        with snapshot(self._engine) as connection:
            name = connection.execute(
                text("SELECT name FROM silver.leagues WHERE league_id = :league_id"),
                params,
            ).scalar()
            if name is None:
                return None
            found = connection.execute(text(_LEAGUE_MATCHES), params).all()
            scope = read_scope(connection, _IN_LEAGUE, params, _OUTDATED)
        return LeagueMatches(
            Ref(league_id, name),
            tuple(
                LeagueMatch(home, away, number(shots), number(xg))
                for home, away, shots, xg in found
            ),
            scope,
            METRIC_VERSION,
        )
