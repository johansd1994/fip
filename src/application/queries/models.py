"""Registered model versions and their stored metrics."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.analytics.cohort import COHORT
from src.application.errors import ResourceNotFound
from src.application.queries.common import Clock, Page, Scope, decode_cursor, page

_KIND = "models"


@dataclass(frozen=True)
class MetricRow:
    split: str
    segment: str
    metric: str
    value: float | None  # None exactly when n is 0
    n: int
    low: float | None
    high: float | None


@dataclass(frozen=True)
class ModelRow:
    id: str
    family: str
    target: str
    phase: str
    state: str
    chosen_by_rule: bool
    feature_version: str
    evaluation_sha256: str
    code_revision: str
    created_at: datetime
    log_loss: tuple[MetricRow, ...]  # over every league, one per split


@dataclass(frozen=True)
class ModelMetrics:
    model: ModelRow
    metrics: tuple[MetricRow, ...]


class ModelQueries(Protocol):
    def list_models(
        self, after: str | None, limit: int
    ) -> tuple[Sequence[ModelRow], Scope]:
        """Ordered by id. The scope counts every version, latest registration."""
        ...

    def model_metrics(
        self, version_id: str, split: str | None, segment: str | None
    ) -> tuple[ModelRow, Sequence[MetricRow]] | None: ...


class ListModels:
    def __init__(self, queries: ModelQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self, cursor: str | None, limit: int) -> Page[ModelRow]:
        # A version id is unique, so the numeric half of the cursor key is unused.
        after = None if cursor is None else decode_cursor(cursor, _KIND, {})[0]
        rows, scope = self._queries.list_models(after, limit + 1)
        return page(
            rows,
            limit,
            lambda row: (row.id, 1),
            _KIND,
            {},
            scope,
            self._clock(),
        )


def models_scope(versions: int, latest: datetime | None) -> Scope:
    """Every version was trained on the cohort's provider and never changes."""
    sources = (COHORT.provider,) if versions else ()
    return Scope(versions, 0, None, latest, sources)


class GetModelMetrics:
    def __init__(self, queries: ModelQueries) -> None:
        self._queries = queries

    def execute(
        self, version_id: str, split: str | None, segment: str | None
    ) -> ModelMetrics:
        found = self._queries.model_metrics(version_id, split, segment)
        if found is None:
            raise ResourceNotFound
        model, rows = found
        return ModelMetrics(model, tuple(rows))
