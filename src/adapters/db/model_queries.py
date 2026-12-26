"""Model versions and their metrics, read from the registry tables."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, Engine, text

from src.adapters.db.read_engine import snapshot
from src.application.queries.common import Scope
from src.application.queries.models import MetricRow, ModelRow, models_scope

_MODEL = """
SELECT version_id AS id, family, target, phase, state, chosen_by_rule,
    feature_version, evaluation_sha256, code_revision, created_at
FROM ml.model_versions
"""
_LIST = f"""{_MODEL}
WHERE CAST(:after AS text) IS NULL OR version_id COLLATE "C" > :after
ORDER BY version_id COLLATE "C"
LIMIT :limit
"""
_COLUMNS = "split, segment, metric, value, n, low, high"
_LOG_LOSS = f"""
SELECT version_id, {_COLUMNS} FROM ml.model_metrics
WHERE version_id = ANY(:ids) AND segment = 'all' AND metric = 'log_loss'
ORDER BY version_id, split DESC
"""
_METRICS = f"""
SELECT {_COLUMNS} FROM ml.model_metrics
WHERE version_id = :id
    AND (CAST(:split AS text) IS NULL OR split = :split)
    AND (CAST(:segment AS text) IS NULL OR segment = :segment)
ORDER BY split DESC, segment, metric
"""


def _models(connection: Connection, rows: Sequence[Any]) -> list[ModelRow]:
    """Each with its headline LogLoss: validation first, then test."""
    ids = [row["id"] for row in rows]
    found: dict[str, list[MetricRow]] = {key: [] for key in ids}
    for row in connection.execute(text(_LOG_LOSS), {"ids": ids}).mappings():
        values = {k: v for k, v in row.items() if k != "version_id"}
        found[row["version_id"]].append(MetricRow(**values))
    return [ModelRow(**row, log_loss=tuple(found[row["id"]])) for row in rows]


class PostgresModelQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_models(
        self, after: str | None, limit: int
    ) -> tuple[Sequence[ModelRow], Scope]:
        with snapshot(self._engine) as connection:
            params = {"after": after, "limit": limit}
            rows = connection.execute(text(_LIST), params).mappings().all()
            total, latest = connection.execute(
                text("SELECT count(*), max(created_at) FROM ml.model_versions")
            ).one()
            return _models(connection, rows), models_scope(total, latest)

    def model_metrics(
        self, version_id: str, split: str | None, segment: str | None
    ) -> tuple[ModelRow, Sequence[MetricRow]] | None:
        params = {"id": version_id, "split": split, "segment": segment}
        with snapshot(self._engine) as connection:
            query = text(f"{_MODEL} WHERE version_id = :id")
            row = connection.execute(query, params).mappings().first()
            if row is None:
                return None
            [model] = _models(connection, [row])
            metrics = connection.execute(text(_METRICS), params).mappings()
            return model, [MetricRow(**found) for found in metrics]
