"""Competitions, their seasons and metadata.coverage."""

from collections.abc import Sequence
from dataclasses import asdict

from sqlalchemy import Connection, Engine, text

from src.adapters.db.query_scope import read_scope
from src.adapters.db.read_engine import snapshot
from src.application.queries.common import Key, Scope
from src.application.queries.fixtures import Ref
from src.application.queries.leagues import (
    CoverageCount,
    CoverageFilters,
    CoverageRow,
    LeagueFilters,
    LeagueRow,
    SeasonCoverage,
)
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
    min(r.kickoff_at) AS first_kickoff_at, max(r.kickoff_at) AS last_kickoff_at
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


def _coverage(
    connection: Connection, season_ids: list[int], provider: str | None
) -> dict[tuple[int, str], CoverageCount]:
    found = connection.execute(
        text(_COVERAGE), {"season_ids": season_ids, "provider": provider}
    )
    return {
        (season_id, capability): CoverageCount(covered, total, observed_at, source)
        for season_id, capability, covered, total, observed_at, source in found
    }


def _capabilities(
    coverage: dict[tuple[int, str], CoverageCount], season_id: int
) -> dict[str, CoverageCount | None]:
    # A capability never collected has no row: unknown, not zero.
    return {kind.value: coverage.get((season_id, kind.value)) for kind in SnapshotKind}


def _seasons(
    connection: Connection, league_ids: list[int], filters: LeagueFilters
) -> dict[int, list[SeasonCoverage]]:
    params = {"league_ids": league_ids, "season": filters.season}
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
