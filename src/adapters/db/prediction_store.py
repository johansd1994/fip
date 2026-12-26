"""ml.predictions: insert only."""

import json
from collections.abc import Sequence

from sqlalchemy import Connection, Engine, text

from src.analytics.cohort import COHORT
from src.application.model_registry import RegistryError
from src.application.ports import PublishedPrediction

# The CSV's fixture ids are ours, and a rebuilt database may number the matches
# differently. Any revision's kickoff counts: the calendar may have been corrected.
_FIXTURES = """
SELECT f.fixture_id, e.external_id, s.label,
    ARRAY(SELECT r.kickoff_at FROM silver.fixture_revisions r
        WHERE r.fixture_id = f.fixture_id)
FROM silver.fixtures f
JOIN silver.seasons s ON s.season_id = f.season_id
JOIN silver.league_external_ids e
    ON e.league_id = s.league_id AND e.provider = :provider
WHERE f.fixture_id = ANY(:ids)
"""
# What must not differ between two publications of one key. The evaluation hash
# may: the row keeps the one that first published it.
_VALUES = (
    "kickoff_at",
    "p_home",
    "p_draw",
    "p_away",
    "expected_home",
    "expected_away",
    "rho",
    "score_matrix",
    "tail",
    "warnings",
    "block",
    "params_sha256",
    "from_registered_artifact",
)
_KEY = ("fixture_id", "version_id", "cutoff_at")
_COLUMNS = (*_KEY, *_VALUES, "evaluation_sha256")
_STORED = (
    f"SELECT {', '.join((*_KEY, *_VALUES))} FROM ml.predictions "
    "WHERE version_id = ANY(:versions)"
)
_INSERT = (
    f"INSERT INTO ml.predictions ({', '.join(_COLUMNS)}) VALUES ("
    + ", ".join(
        "CAST(:score_matrix AS jsonb)" if c == "score_matrix" else f":{c}"
        for c in _COLUMNS
    )
    + ")"
)


def _record(row: PublishedPrediction) -> dict:
    home, away = row.expected_goals or (None, None)
    return {
        **{c: getattr(row, c) for c in _COLUMNS if hasattr(row, c)},
        **dict(zip(("p_home", "p_draw", "p_away"), row.probabilities, strict=True)),
        "expected_home": home,
        "expected_away": away,
        "score_matrix": row.matrix,
        "warnings": list(row.warnings),
    }


def _check_fixtures(
    connection: Connection, rows: Sequence[PublishedPrediction]
) -> None:
    params = {"ids": [r.fixture_id for r in rows], "provider": COHORT.provider}
    found = {
        fixture_id: (league, season, kickoffs)
        for fixture_id, league, season, kickoffs in connection.execute(
            text(_FIXTURES), params
        )
    }
    for row in rows:
        league, season, kickoffs = found.get(row.fixture_id, (None, None, ()))
        if (league, season) != (row.league, row.season) or (
            row.kickoff_at not in kickoffs
        ):
            raise RegistryError(
                f"El partido {row.fixture_id} no es en esta base el de la "
                "evaluación: no se publica."
            )


class PostgresPredictionStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def publish(self, rows: Sequence[PublishedPrediction], *, write: bool) -> int:
        with self._engine.begin() as connection:
            _check_fixtures(connection, rows)
            versions = {"versions": sorted({r.version_id for r in rows})}
            stored = {
                tuple(row[c] for c in _KEY): tuple(row[c] for c in _VALUES)
                for row in connection.execute(text(_STORED), versions).mappings()
            }
            new = []
            seen = set()
            for record in map(_record, rows):
                key = tuple(record[c] for c in _KEY)
                if key in seen:
                    raise RegistryError(
                        f"La predicción del partido {record['fixture_id']} con "
                        f"{record['version_id']} está repetida: no se publica nada."
                    )
                seen.add(key)
                before = stored.get(key)
                if before is None:
                    new.append(record)
                elif before != tuple(record[c] for c in _VALUES):
                    raise RegistryError(
                        f"Ya hay una predicción distinta del partido "
                        f"{record['fixture_id']} con {record['version_id']}: no se "
                        "publica nada."
                    )
            if write and new:
                for record in new:
                    matrix = record["score_matrix"]
                    record["score_matrix"] = (
                        None if matrix is None else json.dumps(matrix, allow_nan=False)
                    )
                connection.execute(text(_INSERT), new)
        return len(new)
