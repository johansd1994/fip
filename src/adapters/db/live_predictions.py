"""ml.live_predictions: one per live state and version, announced as a change."""

from collections.abc import Callable

from sqlalchemy import Engine, RowMapping, text

from src.adapters.db.live_store import LIVE_LOCK_KEY, state_content
from src.analytics.cohort import COHORT
from src.application.ports import IN_PLAY_PHASE, PHASE, PendingState
from src.domain.in_play import InPlayForecast

_CUPS = frozenset(c.external_id for c in COHORT.competitions if c.cup)
_REGISTERED = """
SELECT 1 FROM ml.model_versions WHERE version_id = :version AND phase = :phase
"""
# The latest state of each match of this provider that still has no prediction,
# with the goals of the last M3 forecast published before its kickoff.
_PENDING = """
SELECT s.*, league.external_id AS league, m3.expected_home, m3.expected_away
FROM silver.current_live_states s
JOIN silver.fixtures f ON f.fixture_id = s.fixture_id
JOIN silver.seasons season ON season.season_id = f.season_id
JOIN silver.league_external_ids league
    ON league.league_id = season.league_id AND league.provider = :provider
JOIN silver.current_fixture_revisions r ON r.fixture_id = s.fixture_id
LEFT JOIN LATERAL (
    SELECT u.expected_home, u.expected_away
    FROM ml.upcoming_predictions u
    JOIN ml.model_versions v ON v.version_id = u.version_id
    WHERE u.fixture_id = s.fixture_id AND v.family = 'm3' AND v.phase = :pre_match
        AND u.published_at < r.kickoff_at AND u.expected_home IS NOT NULL
    ORDER BY u.published_at DESC, u.prediction_id DESC
    LIMIT 1
) m3 ON true
WHERE EXISTS (SELECT 1 FROM silver.fixture_external_ids e
        WHERE e.fixture_id = s.fixture_id AND e.provider = :provider)
    AND NOT EXISTS (SELECT 1 FROM ml.live_predictions p
        WHERE p.state_id = s.state_id AND p.version_id = :version)
ORDER BY s.fixture_id
"""
_INSERT = """
INSERT INTO ml.live_predictions
    (state_id, version_id, p_home, p_draw, p_away, unavailable_reason)
VALUES (:state_id, :version, :p_home, :p_draw, :p_away, :reason)
"""
_ANNOUNCE = """
INSERT INTO metadata.live_changes (fixture_id, change_type)
VALUES (:fixture_id, 'prediction')
"""


def _pending(row: RowMapping) -> PendingState:
    home, away = row["expected_home"], row["expected_away"]
    return PendingState(
        state_content(row),
        row["minute_regressed"],
        None if home is None else (home, away),
        cup=row["league"] in _CUPS,
    )


class PostgresLivePredictions:
    """LivePredictionPort."""

    def __init__(self, engine: Engine, provider: str) -> None:
        self._engine = engine
        self._provider = provider

    def predict(
        self,
        version_id: str,
        calculate: Callable[[PendingState], InPlayForecast],
    ) -> int | None:
        params = {
            "version": version_id,
            "phase": IN_PLAY_PHASE,
            "pre_match": PHASE,
            "provider": self._provider,
        }
        failure: Exception | None = None
        # As the live store: each statement sees the previous holder's commit.
        with (
            self._engine.connect().execution_options(
                isolation_level="READ COMMITTED"
            ) as connection,
            connection.begin(),
        ):
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": LIVE_LOCK_KEY}
            )
            if not connection.execute(text(_REGISTERED), params).first():
                return None
            rows = connection.execute(text(_PENDING), params).mappings().all()
            for row in rows:
                try:
                    found = calculate(_pending(row))
                except Exception as error:
                    failure = error
                    continue
                home, draw, away = found.probabilities or (None, None, None)
                connection.execute(
                    text(_INSERT),
                    {
                        "state_id": row["state_id"],
                        "version": version_id,
                        "p_home": home,
                        "p_draw": draw,
                        "p_away": away,
                        "reason": found.reason,
                    },
                )
                connection.execute(text(_ANNOUNCE), {"fixture_id": row["fixture_id"]})
        if failure is not None:
            raise failure
        return len(rows)
