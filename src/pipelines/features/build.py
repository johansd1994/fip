"""Turn what the repository read into validated feature rows."""

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine

from src.adapters.db.feature_store import (
    Stored,
    append_snapshots,
    read_inputs,
    silver_locked,
)
from src.analytics.cohort import COHORT
from src.config.settings import ROOT
from src.domain.feature_schema import FeatureSchema
from src.domain.features import FEATURE_VERSION, FeatureRow, build_features

SCHEMA_PATH = ROOT / "configs" / "features" / f"{FEATURE_VERSION}.json"


@dataclass(frozen=True)
class BuildReport:
    rows: int
    written: int


def load_schema(path: Path = SCHEMA_PATH) -> FeatureSchema:
    data = json.loads(path.read_text(encoding="utf-8"))
    return FeatureSchema(data["version"], data["features"], data["labels"])


def build_rows(inputs: Stored, schema: FeatureSchema) -> list[FeatureRow]:
    for request in inputs.requests:
        COHORT.require_open(request.season)
    rows = build_features(inputs.revisions, inputs.calendar, inputs.requests)
    for row in rows:
        schema.validate(row.values)
    return rows


def build_features_table(engine: Engine, schema: FeatureSchema) -> BuildReport:
    """Compute every open-season row and store the ones that changed."""
    with silver_locked(engine) as connection:
        rows = build_rows(read_inputs(connection), schema)
        written = append_snapshots(connection, schema.version, rows)
    return BuildReport(len(rows), written)
