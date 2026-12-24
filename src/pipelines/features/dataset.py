"""The training dataset: stored features, labels joined here, and a manifest."""

import csv
import io
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from src.analytics.cohort import COHORT, METRIC_VERSION
from src.domain.feature_schema import FeatureSchema
from src.domain.features import result_known_at
from src.ml.splits import LabelledMatch, walk_forward_folds
from src.ml.sufficiency import SUFFICIENT_COVERAGE, coverage, is_sufficient
from src.pipelines.features.load import (
    MetricsOutOfDate,
    StaleFeatures,
    load_features,
)
from src.pipelines.manifest import (
    clear_manifest,
    git_state,
    sha256,
    write_manifest,
)

__all__ = ["MetricsOutOfDate", "StaleFeatures", "write_dataset"]
_KEYS = ("fixture_id", "league", "season", "split", "kickoff", "cutoff")


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    return repr(value) if isinstance(value, float) else str(value)


def _csv(columns: Sequence[str], rows: Sequence[dict]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows([_cell(row[c]) for c in columns] for row in rows)
    return buffer.getvalue().encode("utf-8")


def _labels(goals: tuple[int, int]) -> dict[str, Any]:
    home, away = goals
    result = "H" if home > away else "A" if away > home else "D"
    return {"result_90": result, "goals_home_90": home, "goals_away_90": away}


def _counts(rows: Sequence[dict]) -> dict[str, dict[str, int]]:
    found = Counter((row["split"], row["league"]) for row in rows)
    counts: dict[str, dict[str, int]] = {}
    for (split, league), count in sorted(found.items()):
        counts.setdefault(split, {})[league] = count
    return counts


def _sufficiency(found: dict[str, dict]) -> dict[str, Any]:
    return {
        "threshold": SUFFICIENT_COVERAGE,
        "features": {
            name: "sufficient" if is_sufficient(by_split) else "exploratory"
            for name, by_split in found.items()
        },
    }


def write_dataset(engine: Engine, out: Path, schema: FeatureSchema) -> dict[str, Any]:
    """Everything in manifest["content"] depends only on code and data."""
    loaded = load_features(engine, schema)
    inputs, built, labels = loaded.inputs, loaded.built, loaded.labels

    requests = {r.fixture_id: r for r in inputs.requests}
    roles = {s.label: s.role.value for s in COHORT.seasons}
    known_at = result_known_at(inputs.revisions)
    rows, matches = [], []
    for row in built:
        fixture = row.fixture_id
        if fixture not in labels:  # no result yet, so nothing to learn from
            continue
        request = requests[fixture]
        split = roles[request.season]
        rows.append(
            {
                "fixture_id": fixture,
                "league": request.league,
                "season": request.season,
                "split": split,
                "kickoff": request.kickoff,
                "cutoff": row.cutoff,
                **loaded.values[fixture],
                **_labels(labels[fixture]),
            }
        )
        matches.append(
            LabelledMatch(
                fixture, split, request.kickoff, row.cutoff, known_at[fixture]
            )
        )

    columns = (*_KEYS, *schema.active, *(label["name"] for label in schema.labels))
    data = _csv(columns, rows)
    out.mkdir(parents=True, exist_ok=True)
    clear_manifest(out)
    (out / "dataset.csv").write_bytes(data)
    found = coverage(schema.active, rows)
    return write_manifest(
        out,
        {
            "git": git_state(),
            "feature_version": schema.version,
            "schema_sha256": schema.source_sha256,
            "metric_version": METRIC_VERSION,
            "dataset_sha256": sha256(data),
            "seeds": [],  # nothing is sampled
            "rows": len(rows),
            "without_result": len(built) - len(rows),
            "counts": _counts(rows),
            "coverage": found,
            "sufficiency": _sufficiency(found),
            "folds": [
                {
                    "month": fold.month,
                    "train": len(fold.train),
                    "validation": len(fold.validation),
                }
                for fold in walk_forward_folds(matches)
            ],
        },
    )
