"""Every query of the EDA report.

Sealing lives here: only RESULTS returns goals or points, it takes no season from
its caller and it selects the unsealed seasons of the cohort by allow list. The
other queries return counts, dates, statuses and missingness; QUALITY compares
scores of every season but returns only how many rows differ.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, RowMapping, text

from src.adapters.db.gold_store import SOURCE_SQL, source_params
from src.analytics.cohort import COHORT, METRIC_VERSION
from src.analytics.eda import MatchResult

_FIXTURES = """
WITH base AS (
    SELECT f.fixture_id, f.season_id, f.home_team_id, f.away_team_id,
        l.external_id AS league, s.label AS season, r.stage, r.status,
        r.kickoff_at, r.venue_id, r.ft_home IS NULL AS score_missing,
        r.observed_at
    FROM silver.fixtures f
    JOIN silver.seasons s USING (season_id)
    JOIN silver.league_external_ids l
        ON l.league_id = s.league_id AND l.provider = :provider
    LEFT JOIN silver.current_fixture_revisions r USING (fixture_id)
)
"""

_GOLD = """
SELECT fixture_id, count(*) AS teams, count(shots) AS shots, count(xg) AS xg
FROM gold.team_match_metrics WHERE metric_version = :version GROUP BY fixture_id
"""

_DETAIL = {
    "statistics": "current_fixture_statistics",
    "lineups": "current_fixture_lineups",
    "events": "current_fixture_events",
    "players": "current_player_statistics",
    "injuries": "current_injury_observations",
}

_COVERAGE = f"""{_FIXTURES}
SELECT b.league, b.season, b.stage, count(*) AS fixtures,
    min(b.kickoff_at AT TIME ZONE 'UTC')::date AS first_day,
    max(b.kickoff_at AT TIME ZONE 'UTC')::date AS last_day,
    count(*) FILTER (WHERE b.venue_id IS NULL) AS venue_missing,
    count(*) FILTER (WHERE b.score_missing) AS score_missing,
    count(*) FILTER (WHERE g.teams = 2) AS gold,
    count(*) FILTER (WHERE g.shots = 2) AS shots,
    count(*) FILTER (WHERE g.xg = 2) AS xg,
    {", ".join(
        f"count(*) FILTER (WHERE EXISTS (SELECT 1 FROM silver.{view} v "
        f"WHERE v.fixture_id = b.fixture_id)) AS {name}"
        for name, view in _DETAIL.items()
    )}
FROM base b LEFT JOIN ({_GOLD}) g USING (fixture_id)
GROUP BY b.league, b.season, b.stage
ORDER BY b.league, b.season, b.stage
"""

_STATUSES = f"""{_FIXTURES}
SELECT league, season, stage, status, count(*) AS fixtures FROM base
GROUP BY league, season, stage, status ORDER BY league, season, stage, status
"""

_TEAM_MATCHES = f"""{_FIXTURES}
SELECT league, season, stage, team_id, count(*) AS matches FROM base
CROSS JOIN LATERAL (VALUES (home_team_id), (away_team_id)) AS t (team_id)
GROUP BY league, season, stage, team_id ORDER BY league, season, stage, team_id
"""

_NEW_GOLD = (
    "fixture_id, team_id, is_home, goals_for, goals_against, points, shots, xg, "
    "xg_provider, revision_no"
)

_QUALITY = f"""{_FIXTURES},
fresh AS ({SOURCE_SQL}),
stored AS (
    SELECT {_NEW_GOLD} FROM gold.team_match_metrics WHERE metric_version = :version
)
SELECT
    (SELECT count(*) FROM (
        SELECT fixture_id FROM silver.fixture_external_ids
        WHERE provider = :provider GROUP BY fixture_id HAVING count(*) > 1) d
    ) AS duplicate_external_ids,
    (SELECT count(*) FROM (
        SELECT 1 FROM base GROUP BY season_id, home_team_id, away_team_id,
            (kickoff_at AT TIME ZONE 'UTC')::date HAVING count(*) > 1) d
    ) AS duplicate_matches,
    (SELECT count(*) FROM base WHERE status IS NULL) AS without_revision,
    (SELECT count(*) FROM base
        WHERE status = ANY(:finished) AND score_missing) AS finished_without_score,
    (SELECT count(*) FROM (SELECT {_NEW_GOLD} FROM fresh EXCEPT
        SELECT * FROM stored) d)
    + (SELECT count(*) FROM (SELECT * FROM stored EXCEPT
        SELECT {_NEW_GOLD} FROM fresh) d) AS gold_out_of_date,
    (SELECT count(*) FROM bronze.quarantine
        WHERE resolved_at IS NULL) AS open_quarantine,
    (SELECT count(*) FROM metadata.mapping_reviews
        WHERE decision IS NULL) AS open_mapping_reviews
"""

_RESULTS = f"""{_FIXTURES}
SELECT b.league, b.season, b.stage,
    (b.kickoff_at AT TIME ZONE 'UTC')::date AS day,
    h.goals_for AS home_goals, a.goals_for AS away_goals,
    h.points AS home_points, a.points AS away_points
FROM base b
JOIN gold.team_match_metrics h ON h.fixture_id = b.fixture_id
    AND h.is_home AND h.metric_version = :version
JOIN gold.team_match_metrics a ON a.fixture_id = b.fixture_id
    AND NOT a.is_home AND a.metric_version = :version
WHERE b.season = ANY(:open_seasons)
ORDER BY b.kickoff_at, b.fixture_id
"""

_OBSERVED = f"""{_FIXTURES}
SELECT min(observed_at AT TIME ZONE 'UTC')::date AS first_day,
    max(observed_at AT TIME ZONE 'UTC')::date AS last_day
FROM base
"""

_PAYLOADS = """
SELECT sha256 FROM bronze.raw_payloads WHERE provider = :provider
ORDER BY endpoint, canonical_params::text, observed_at, sha256
"""

QUERIES = {
    "coverage": _COVERAGE,
    "statuses": _STATUSES,
    "team_matches": _TEAM_MATCHES,
    "quality": _QUALITY,
    "results": _RESULTS,
    "observed": _OBSERVED,
    "payloads": _PAYLOADS,
}


@contextmanager
def read_only(engine: Engine) -> Iterator[Connection]:
    """One snapshot for the whole report, unable to write."""
    with (
        engine.connect().execution_options(
            isolation_level="REPEATABLE READ", postgresql_readonly=True
        ) as connection,
        connection.begin(),
    ):
        yield connection


def fetch(connection: Connection, name: str) -> Sequence[RowMapping]:
    params = source_params() | {
        "version": METRIC_VERSION,
        "open_seasons": list(COHORT.open_seasons),
    }
    return connection.execute(text(QUERIES[name]), params).mappings().all()


def open_results(connection: Connection) -> list[MatchResult]:
    return [
        MatchResult(
            row["league"],
            row["season"],
            COHORT.group(row["league"], row["stage"]),
            row["day"],
            row["home_goals"],
            row["away_goals"],
            row["home_points"],
            row["away_points"],
        )
        for row in fetch(connection, "results")
    ]
