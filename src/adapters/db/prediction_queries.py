"""The published prediction of one match."""

from sqlalchemy import Engine, RowMapping, text

from src.adapters.db.card_api_queries import counting_cards
from src.adapters.db.read_engine import snapshot
from src.adapters.db.upcoming_queries import counting_rows
from src.analytics.cohort import COHORT
from src.application.ports import PHASE, TARGET
from src.application.queries.predictions import PredictionLookup, StoredPrediction

_LOOKUP = """
SELECT
    (SELECT e.external_id FROM silver.league_external_ids e
        WHERE e.league_id = s.league_id AND e.provider = :provider) AS competition,
    c.version_id AS champion,
    EXISTS (SELECT 1 FROM ml.model_versions v
        WHERE v.version_id = COALESCE(CAST(:version AS text), c.version_id)
    ) AS known_version,
    r.kickoff_at
FROM silver.fixtures f
JOIN silver.seasons s ON s.season_id = f.season_id
LEFT JOIN silver.current_fixture_revisions r ON r.fixture_id = f.fixture_id
LEFT JOIN ml.model_versions c
    ON c.state = 'champion' AND c.target = :target AND c.phase = :phase
WHERE f.fixture_id = :fixture
"""

# A corrected calendar can leave two cutoffs: the later one is served.
_PREDICTION = """
SELECT p.*, v.family, v.phase, v.feature_version
FROM ml.predictions p
JOIN ml.model_versions v ON v.version_id = p.version_id
WHERE p.fixture_id = :fixture AND p.version_id = :version
ORDER BY p.cutoff_at DESC
LIMIT 1
"""


_PUBLISHED = """
SELECT min(kickoff_at), max(kickoff_at) FROM ml.predictions
WHERE version_id = :version
"""


def _stored(row: RowMapping) -> StoredPrediction:
    home, away = row["expected_home"], row["expected_away"]
    return StoredPrediction(
        version_id=row["version_id"],
        family=row["family"],
        phase=row["phase"],
        cutoff_at=row["cutoff_at"],
        kickoff_at=row["kickoff_at"],
        block=row["block"],
        probabilities=(row["p_home"], row["p_draw"], row["p_away"]),
        expected_goals=None if home is None else (home, away),
        rho=row["rho"],
        matrix=row["score_matrix"],
        tail=row["tail"],
        feature_version=row["feature_version"],
        warnings=tuple(row["warnings"]),
        evaluation_sha256=row["evaluation_sha256"],
        params_sha256=row["params_sha256"],
        from_registered_artifact=row["from_registered_artifact"],
        published_at=row["published_at"],
    )


class PostgresPredictionQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def fixture_prediction(
        self, fixture_id: int, version_id: str | None
    ) -> PredictionLookup | None:
        params = {
            "fixture": fixture_id,
            "version": version_id,
            "provider": COHORT.provider,
            "target": TARGET,
            "phase": PHASE,
        }
        with snapshot(self._engine) as connection:
            found = connection.execute(text(_LOOKUP), params).mappings().first()
            if found is None:
                return None
            asked = params | {"version": version_id or found["champion"]}
            row = connection.execute(text(_PREDICTION), asked).mappings().first()
            published = upcoming = cards = None
            if row is None:
                upcoming = counting_rows(connection, [fixture_id]).get(fixture_id)
                cards = counting_cards(connection, [fixture_id]).get(fixture_id)
                first, last = connection.execute(text(_PUBLISHED), asked).one()
                published = None if first is None else (first, last)
        return PredictionLookup(
            found["competition"],
            found["champion"],
            found["known_version"],
            None if row is None else _stored(row),
            found["kickoff_at"],
            published,
            upcoming,
            cards,
        )
