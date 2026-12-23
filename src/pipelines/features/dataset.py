"""The training dataset: stored features, labels joined here, and a manifest."""

import csv
import io
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from src.adapters.db.eda_queries import read_only
from src.adapters.db.feature_store import (
    current_snapshots,
    metrics_differences,
    read_inputs,
    read_labels,
)
from src.analytics.cohort import COHORT, METRIC_VERSION
from src.domain.feature_schema import FeatureSchema
from src.domain.features import result_known_at
from src.ml.splits import LabelledMatch, walk_forward_folds
from src.pipelines.features.build import SCHEMA_PATH, build_rows
from src.pipelines.manifest import (
    clear_manifest,
    git_state,
    sha256,
    write_manifest,
)

# A project convention (A04-04), not a statistical guarantee.
SUFFICIENT_COVERAGE = 0.8
_KEYS = ("fixture_id", "league", "season", "split", "kickoff", "cutoff")


class MetricsOutOfDate(Exception):
    """gold.team_match_metrics does not agree with silver."""


class StaleFeatures(Exception):
    """gold.match_features is not what silver gives now."""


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


def _coverage(names: Sequence[str], rows: Sequence[dict]) -> dict[str, dict]:
    splits = {
        split: [r for r in rows if r["split"] == split]
        for split in ("train", "validation")
    }
    return {
        name: {
            split: (
                sum(r[name] is not None for r in found) / len(found) if found else None
            )
            for split, found in splits.items()
        }
        for name in names
    }


def _sufficiency(coverage: dict[str, dict]) -> dict[str, Any]:
    return {
        "threshold": SUFFICIENT_COVERAGE,
        "features": {
            name: (
                "active"
                if all(
                    share is not None and share >= SUFFICIENT_COVERAGE
                    for share in by_split.values()
                )
                else "exploratory"
            )
            for name, by_split in coverage.items()
        },
    }


def write_dataset(engine: Engine, out: Path, schema: FeatureSchema) -> dict[str, Any]:
    """Everything in manifest["content"] depends only on code and data."""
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
                **stored[fixture].values,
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
    coverage = _coverage(schema.active, rows)
    return write_manifest(
        out,
        {
            "git": git_state(),
            "feature_version": schema.version,
            "schema_sha256": sha256(SCHEMA_PATH.read_bytes()),
            "metric_version": METRIC_VERSION,
            "dataset_sha256": sha256(data),
            "seeds": [],  # nothing is sampled
            "rows": len(rows),
            "without_result": len(built) - len(rows),
            "counts": _counts(rows),
            "coverage": coverage,
            "sufficiency": _sufficiency(coverage),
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
