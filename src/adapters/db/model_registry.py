"""ml.model_versions, ml.model_metrics and ml.model_promotions."""

import json
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Connection, Engine, text

from src.application.ports import (
    ModelMetric,
    ModelState,
    ModelVersion,
    Promotion,
    PromotionKind,
)

_COLUMNS = (
    "version_id",
    "family",
    "target",
    "phase",
    "state",
    "hyperparameters",
    "fallback_hyperparameters",
    "chosen_by_rule",
    "feature_version",
    "schema_sha256",
    "dataset_sha256",
    "model_source_sha256",
    "evaluation_sha256",
    "artifact_path",
    "artifact_sha256",
    "code_revision",
    "mlflow_run_id",
)
_JSON = ("hyperparameters", "fallback_hyperparameters")
_INSERT = (
    f"INSERT INTO ml.model_versions ({', '.join(_COLUMNS)}) VALUES ("
    + ", ".join(f"CAST(:{c} AS jsonb)" if c in _JSON else f":{c}" for c in _COLUMNS)
    + ") ON CONFLICT (version_id) DO NOTHING"
)
_LINK_RUN = (
    "UPDATE ml.model_versions SET mlflow_run_id = :mlflow_run_id "
    "WHERE version_id = :version_id AND mlflow_run_id IS NULL"
)
_METRIC = (
    "INSERT INTO ml.model_metrics "
    "(version_id, split, segment, metric, value, n, low, high) VALUES "
    "(:version_id, :split, :segment, :metric, :value, :n, :low, :high)"
)
_STORED_METRICS = (
    "SELECT split, segment, metric, value, n, low, high FROM ml.model_metrics "
    "WHERE version_id = :id AND split = :split"
)
_SELECT = f"SELECT {', '.join(_COLUMNS)}, created_at FROM ml.model_versions"
_HISTORY = (
    "SELECT previous_version_id, version_id, kind, reason, against_rule, target, "
    "phase, promoted_at FROM ml.model_promotions "
    "WHERE target = :target AND phase = :phase ORDER BY promotion_id"
)


def _version(row: Any) -> ModelVersion:
    return ModelVersion(**{**row, "state": ModelState(row["state"])})


def _champion(connection: Connection, target: str, phase: str) -> ModelVersion | None:
    row = (
        connection.execute(
            text(
                f"{_SELECT} WHERE state = 'champion' "
                "AND target = :target AND phase = :phase"
            ),
            {"target": target, "phase": phase},
        )
        .mappings()
        .first()
    )
    return None if row is None else _version(row)


def stored_versions(connection: Connection) -> list[ModelVersion]:
    found = connection.execute(text(f"{_SELECT} ORDER BY created_at, version_id"))
    return [_version(row) for row in found.mappings()]


def _history(connection: Connection, target: str, phase: str) -> list[Promotion]:
    found = connection.execute(text(_HISTORY), {"target": target, "phase": phase})
    return [
        Promotion(**{**row, "kind": PromotionKind(row["kind"])})
        for row in found.mappings()
    ]


class _Transaction:
    def __init__(self, connection: Connection, target: str, phase: str) -> None:
        self._connection, self._target, self._phase = connection, target, phase

    def version(self, version_id: str) -> ModelVersion | None:
        row = (
            self._connection.execute(
                text(
                    f"{_SELECT} WHERE version_id = :id "
                    "AND target = :target AND phase = :phase"
                ),
                {"id": version_id, "target": self._target, "phase": self._phase},
            )
            .mappings()
            .first()
        )
        return None if row is None else _version(row)

    def champion(self) -> ModelVersion | None:
        return _champion(self._connection, self._target, self._phase)

    def history(self) -> list[Promotion]:
        return _history(self._connection, self._target, self._phase)

    def apply(self, change: Promotion) -> None:
        # Retire first: the unique index admits one champion at any moment.
        for version_id, state in (
            (change.previous_version_id, ModelState.RETIRED),
            (change.version_id, ModelState.CHAMPION),
        ):
            self._connection.execute(
                text(
                    "UPDATE ml.model_versions SET state = :state "
                    "WHERE version_id = :id"
                ),
                {"state": state.value, "id": version_id},
            )
        self._connection.execute(
            text(
                "INSERT INTO ml.model_promotions (target, phase, "
                "previous_version_id, version_id, kind, reason, against_rule) "
                "VALUES (:target, :phase, :previous, :version, :kind, :reason, "
                ":against_rule)"
            ),
            {
                "target": self._target,
                "phase": self._phase,
                "previous": change.previous_version_id,
                "version": change.version_id,
                "kind": change.kind.value,
                "reason": change.reason,
                "against_rule": change.against_rule,
            },
        )


class PostgresModelRegistry:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(
        self, entries: Sequence[tuple[ModelVersion, Sequence[ModelMetric]]]
    ) -> list[str]:
        new = []
        with self._engine.begin() as connection:
            for found, metrics in entries:
                row = {c: getattr(found, c) for c in _COLUMNS}
                row |= {c: json.dumps(dict(row[c]), allow_nan=False) for c in _JSON}
                row["state"] = ModelState.CANDIDATE.value
                if not connection.execute(text(_INSERT), row).rowcount:
                    if found.mlflow_run_id:
                        connection.execute(text(_LINK_RUN), row)
                    continue
                new.append(found.version_id)
                for metric in metrics:
                    connection.execute(
                        text(_METRIC),
                        {"version_id": found.version_id, **vars(metric)},
                    )
        return new

    @contextmanager
    def locked(self, target: str, phase: str) -> Iterator[_Transaction]:
        # Each statement must see what the previous holder of the lock committed.
        with (
            self._engine.connect().execution_options(
                isolation_level="READ COMMITTED"
            ) as connection,
            connection.begin(),
        ):
            connection.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                {"key": f"ml.champion/{target}/{phase}"},
            )
            yield _Transaction(connection, target, phase)

    def champion(self, target: str, phase: str) -> ModelVersion | None:
        with self._engine.connect() as connection:
            return _champion(connection, target, phase)

    def versions(self) -> list[ModelVersion]:
        with self._engine.connect() as connection:
            return stored_versions(connection)

    def history(self, target: str, phase: str) -> list[Promotion]:
        with self._engine.connect() as connection:
            return _history(connection, target, phase)

    def add_metrics(self, entries: Mapping[str, Sequence[ModelMetric]]) -> list[str]:
        differ = []
        with self._engine.begin() as connection:
            for version_id, metrics in entries.items():
                # Held to the end: two runs cannot both find the split empty.
                connection.execute(
                    text(
                        "SELECT 1 FROM ml.model_versions WHERE version_id = :id "
                        "FOR UPDATE"
                    ),
                    {"id": version_id},
                )
                for split in sorted({m.split for m in metrics}):
                    wanted = {m for m in metrics if m.split == split}
                    found = connection.execute(
                        text(_STORED_METRICS),
                        {"id": version_id, "split": split},
                    )
                    stored = {ModelMetric(**row) for row in found.mappings()}
                    if not stored:
                        for metric in wanted:
                            connection.execute(
                                text(_METRIC),
                                {"version_id": version_id, **vars(metric)},
                            )
                    elif stored != wanted:
                        differ.append(version_id)
        return differ

    def metrics(self, segment: str, metric: str, split: str) -> dict[str, ModelMetric]:
        with self._engine.connect() as connection:
            found = connection.execute(
                text(
                    "SELECT version_id, split, segment, metric, value, n, low, high "
                    "FROM ml.model_metrics "
                    "WHERE segment = :segment AND metric = :metric "
                    "AND split = :split"
                ),
                {"segment": segment, "metric": metric, "split": split},
            )
            return {
                row["version_id"]: ModelMetric(
                    **{k: v for k, v in row.items() if k != "version_id"}
                )
                for row in found.mappings()
            }
