"""Run the boosting comparison and write everything, manifest last."""

import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

from threadpoolctl import threadpool_limits

from src.analytics.stats import REPLICATES, SEED
from src.domain.feature_schema import FeatureSchema
from src.ml.baselines.contract import Data
from src.ml.boosting.evaluation import (
    DEFAULT_BOOSTING_GRIDS,
    ORDER,
    PLAN,
    BoostingGrids,
    evaluate_boosting,
)
from src.ml.boosting.models import BOOSTING
from src.ml.boosting.models import SEED as MODEL_SEED
from src.ml.evaluation.walk import build_blocks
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
from src.pipelines.models.report import boosting_card, render_boosting, render_runtime
from src.pipelines.models.summary import (
    ablation,
    counts,
    decision_record,
    metric_rows,
    summarise,
)

_CANDIDATES = tuple(BOOSTING)
# (model, base) rows of the ablation table.
_ABLATION = tuple(
    (model, name)
    for name in _CANDIDATES
    for model in (f"{name}_elo", name, f"{name}_all")
)


def write_boosting(
    data: Data,
    out: Path,
    artifacts: Path,
    schema: FeatureSchema,
    grids: BoostingGrids | None = None,
    *,
    workers: int | None = None,
) -> dict[str, Any]:
    """Everything in manifest["content"] depends only on code and data."""
    grids = grids or DEFAULT_BOOSTING_GRIDS
    seconds: dict[str, float] = {}
    start = perf_counter()
    with threadpool_limits(limits=1):
        result = evaluate_boosting(data, grids, workers=workers, seconds=seconds)
        summary = summarise(data.matches, result, ORDER, PLAN)
        ablated = ablation(summary.matches, result, _ABLATION)
    total = perf_counter() - start
    blocks = build_blocks(data)
    content: dict[str, Any] = {
        "git": git_state(),
        "model_source_sha256": model_source_sha256(),
        "feature_version": schema.version,
        "schema_sha256": schema.source_sha256,
        "dataset_sha256": dataset_sha256(data),
        "features": list(data.features),
        "ablation_features": list(data.active),
        "libraries": library_versions(
            (*NUMERIC_LIBRARIES, "xgboost", "lightgbm", "matplotlib")
        ),
        "seeds": {"bootstrap": SEED, "replicates": REPLICATES, "model": MODEL_SEED},
        "grids": asdict(grids),
        "hyperparameters": result.hyperparameters,
        "tuning_grid": result.grid,
        "n": counts(data.matches, result, blocks),
        "decision": decision_record(summary.decision),
        "metrics": metric_rows(summary),
        "ablation": ablated,
        "fallbacks": result.fallbacks,
    }
    reports = {
        "report.md": render_boosting(summary, result, content).encode("utf-8"),
        **render_charts(summary),
        **{
            f"model_card_{name}.md": boosting_card(
                name, summary, result, content
            ).encode("utf-8")
            for name in _CANDIDATES
        },
    }
    stored = artifact_files(data, blocks, result)
    out.mkdir(parents=True, exist_ok=True)
    clear_manifest(out)
    for folder, files in ((artifacts, stored), (out, reports)):
        for name, value in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(value)
    # Times change between runs: kept out of the hashed outputs.
    (out / "runtime.md").write_text(
        render_runtime(seconds, total), encoding="utf-8", newline="\n"
    )
    content["outputs"] = {
        **{name: sha256(value) for name, value in reports.items()},
        **{PREFIX + name: sha256(value) for name, value in stored.items()},
    }
    # As a reader of the file will see it: tuples become lists.
    return write_manifest(out, json.loads(json.dumps(content, allow_nan=False)))
