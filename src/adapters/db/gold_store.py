"""gold.team_match_metrics, rebuilt from the current silver views."""

from dataclasses import dataclass

from sqlalchemy import Engine, text

from src.adapters.db.silver_common import SILVER_LOCK_KEY
from src.analytics.cohort import COHORT, METRIC_VERSION
from src.domain.fixtures import FINISHED_STATUSES

_COLUMNS = (
    "is_home",
    "goals_for",
    "goals_against",
    "points",
    "shots",
    "xg",
    "xg_provider",
    "revision_no",
)
SOURCE_COLUMNS = ", ".join(("fixture_id", "team_id", *_COLUMNS))

# Two rows per finished fixture. ft_* is the 90-minute score.
SOURCE_SQL = """
SELECT f.fixture_id, t.team_id, t.is_home, t.goals_for, t.goals_against,
    CASE WHEN t.goals_for > t.goals_against THEN 3
         WHEN t.goals_for = t.goals_against THEN 1
         ELSE 0 END AS points,
    s.value AS shots, x.value AS xg,
    CASE WHEN x.value IS NOT NULL THEN x.provider END AS xg_provider,
    r.revision_no
FROM silver.fixtures f
JOIN silver.current_fixture_revisions r USING (fixture_id)
CROSS JOIN LATERAL (VALUES
    (f.home_team_id, true, r.ft_home, r.ft_away),
    (f.away_team_id, false, r.ft_away, r.ft_home)
) AS t (team_id, is_home, goals_for, goals_against)
LEFT JOIN silver.current_fixture_statistics s
    ON s.fixture_id = f.fixture_id AND s.team_id = t.team_id
    AND s.provider = :provider AND s.stat_code = 'total_shots'
LEFT JOIN silver.current_fixture_statistics x
    ON x.fixture_id = f.fixture_id AND x.team_id = t.team_id
    AND x.provider = :provider AND x.stat_code = 'expected_goals'
WHERE r.status = ANY(:finished) AND r.ft_home IS NOT NULL
"""

# A row that changed side goes too: flipping both in place breaks the unique key.
_DELETE_SQL = f"""
DELETE FROM gold.team_match_metrics g
WHERE g.metric_version = :version AND NOT EXISTS (
    SELECT 1 FROM ({SOURCE_SQL}) n
    WHERE n.fixture_id = g.fixture_id AND n.team_id = g.team_id
        AND n.is_home = g.is_home)
"""

# A row is written only when something in it differs.
_UPSERT_SQL = f"""
INSERT INTO gold.team_match_metrics AS g
    (fixture_id, team_id, metric_version, {", ".join(_COLUMNS)}, computed_at)
SELECT fixture_id, team_id, :version, {", ".join(_COLUMNS)}, now()
FROM ({SOURCE_SQL}) n
ON CONFLICT (fixture_id, team_id, metric_version) DO UPDATE SET
    {", ".join(f"{c} = excluded.{c}" for c in (*_COLUMNS, "computed_at"))}
WHERE ({", ".join(f"g.{c}" for c in _COLUMNS)})
    IS DISTINCT FROM ({", ".join(f"excluded.{c}" for c in _COLUMNS)})
RETURNING (xmax = 0) AS inserted
"""


@dataclass(frozen=True)
class MetricsReport:
    inserted: int
    updated: int
    deleted: int


def source_params() -> dict:
    return {"provider": COHORT.provider, "finished": sorted(FINISHED_STATUSES)}


def refresh_team_match_metrics(engine: Engine) -> MetricsReport:
    """All seasons, sealed ones included: sealing concerns reports."""
    params = source_params() | {"version": METRIC_VERSION}
    # Silver writers hold the same lock, so both statements see the same silver.
    with (
        engine.connect().execution_options(
            isolation_level="READ COMMITTED"
        ) as connection,
        connection.begin(),
    ):
        connection.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": SILVER_LOCK_KEY}
        )
        deleted = connection.execute(text(_DELETE_SQL), params).rowcount
        written = connection.execute(text(_UPSERT_SQL), params).scalars().all()
    inserted = sum(written)
    return MetricsReport(inserted, len(written) - inserted, deleted)
