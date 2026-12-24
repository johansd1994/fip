"""One read-only look at the readable seasons, refused when anything is stale."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine

from src.adapters.db.eda_queries import read_only
from src.adapters.db.feature_store import (
    Stored,
    current_snapshots,
    metrics_differences,
    read_inputs,
    read_labels,
)
from src.analytics.cohort import Opening
from src.domain.feature_schema import FeatureSchema
from src.domain.features import FeatureRow
from src.pipelines.features.build import build_rows


class MetricsOutOfDate(Exception):
    """gold.team_match_metrics does not agree with silver."""


class StaleFeatures(Exception):
    """gold.match_features is not what silver gives now."""


@dataclass(frozen=True)
class Loaded:
    inputs: Stored
    built: list[FeatureRow]
    values: dict[int, dict[str, Any]]  # the stored features of each built row
    labels: dict[int, tuple[int, int]]


def load_features(engine: Engine, schema: FeatureSchema) -> Loaded:
    with read_only(engine) as connection:
        if metrics_differences(connection):
            raise MetricsOutOfDate
        inputs = read_inputs(connection)
        built = build_rows(inputs, schema)
        stored = current_snapshots(
            connection, schema.version, [row.fixture_id for row in built]
        )
        labels = read_labels(connection)
    if not all(
        r.fixture_id in stored and stored[r.fixture_id].matches(r) for r in built
    ):
        raise StaleFeatures
    values = {r.fixture_id: stored[r.fixture_id].values for r in built}
    return Loaded(inputs, built, values, labels)


def compute_features(engine: Engine, schema: FeatureSchema, opening: Opening) -> Loaded:
    """Open seasons plus the opened one, computed in memory from one look.

    Nothing is written: gold.match_features and the open-season dataset hash stay
    as they are.
    """
    with read_only(engine) as connection:
        if metrics_differences(connection, opening):
            raise MetricsOutOfDate
        inputs = read_inputs(connection, opening)
        built = build_rows(inputs, schema, opening)
        labels = read_labels(connection, opening)
    values = {r.fixture_id: r.values for r in built}
    return Loaded(inputs, built, values, labels)
