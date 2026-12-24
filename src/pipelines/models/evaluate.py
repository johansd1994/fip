"""Run the walk-forward evaluation and write everything, manifest last."""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from threadpoolctl import threadpool_limits

from src.analytics.stats import REPLICATES, SEED
from src.domain.feature_schema import FeatureSchema
from src.ml.baselines.contract import Data
from src.ml.evaluation.walk import DEFAULT_GRIDS, Grids, build_blocks, evaluate
from src.pipelines.manifest import (
    clear_manifest,
    git_state,
    library_versions,
    sha256,
    write_manifest,
)
from src.pipelines.models.artifacts import (
    NUMERIC_LIBRARIES,
    PREFIX,
    artifact_files,
    dataset_sha256,
    model_source_sha256,
)
from src.pipelines.models.charts import render_charts
from src.pipelines.models.report import model_card, render
from src.pipelines.models.summary import (
    counts,
    decision_record,
    metric_rows,
    summarise,
)


def write_evaluation(
    data: Data,
    out: Path,
    artifacts: Path,
    schema: FeatureSchema,
    grids: Grids = DEFAULT_GRIDS,
) -> dict[str, Any]:
    """Everything in manifest["content"] depends only on code and data."""
    # Parallel BLAS may add in another order and change the last bits.
    with threadpool_limits(limits=1):
        result = evaluate(data, grids)
        summary = summarise(data.matches, result)
    blocks = build_blocks(data)
    content: dict[str, Any] = {
        "git": git_state(),
        "model_source_sha256": model_source_sha256(),
        "feature_version": schema.version,
        "schema_sha256": schema.source_sha256,
        "dataset_sha256": dataset_sha256(data),
        "features": list(data.features),
        "libraries": library_versions((*NUMERIC_LIBRARIES, "matplotlib")),
        "seeds": {"bootstrap": SEED, "replicates": REPLICATES},
        "grids": asdict(grids),
        "hyperparameters": result.hyperparameters,
        "tuning_grid": result.grid,
        "n": counts(data.matches, result, blocks),
        "decision": decision_record(summary.decision),
        "metrics": metric_rows(summary),
        "fallbacks": result.fallbacks,
    }
    reports = {
        "report.md": render(summary, result, content).encode("utf-8"),
        **render_charts(summary),
        **{
            f"model_card_{name}.md": model_card(name, summary, result, content).encode(
                "utf-8"
            )
            for name in result.hyperparameters
        },
    }
    stored = artifact_files(data, blocks, result)
    out.mkdir(parents=True, exist_ok=True)
    clear_manifest(out)
    for folder, files in ((artifacts, stored), (out, reports)):
        for name, value in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(value)
    content["outputs"] = {
        **{name: sha256(value) for name, value in reports.items()},
        **{PREFIX + name: sha256(value) for name, value in stored.items()},
    }
    # As a reader of the file will see it: tuples become lists.
    return write_manifest(out, json.loads(json.dumps(content, allow_nan=False)))
