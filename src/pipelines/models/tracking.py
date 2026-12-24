"""One finished evaluation as a run: values, manifest, report, charts and cards.

The block parameters are not copied: the manifest holds their hashes.
"""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.application.ports import EvaluationRun, RunTrackerPort
from src.pipelines.manifest import sha256
from src.pipelines.models.artifacts import PREFIX
from src.pipelines.models.predict import read_manifest

_INDEX = "runs.json"  # evaluation hash to run id, so register needs no mlflow
_ORIGIN = (
    "dataset_sha256",
    "schema_sha256",
    "model_source_sha256",
    "feature_version",
)


class TrackingError(Exception):
    """The message is for the user and carries no data."""


def _metrics(content: Mapping[str, Any]) -> dict[str, float]:
    found = {}
    for row in content.get("metrics", ()):
        name = f"{row['model']}.{row['segment']}.{row['metric']}"
        found[f"{name}.n"] = float(row["n"])
        for key, suffix in (("value", ""), ("low", ".low"), ("high", ".high")):
            if row[key] is not None:
                found[name + suffix] = row[key]
    return found


def _params(content: Mapping[str, Any]) -> dict[str, str]:
    return {
        **{key: str(content[key]) for key in _ORIGIN},
        "commit": str(content["git"]["commit"]),
        "dirty": str(content["git"]["dirty"]),
        "choice": content["decision"]["choice"],
        **{
            f"{model}.{name}": str(value)
            for model, chosen in content["hyperparameters"].items()
            for name, value in chosen.items()
        },
    }


def tracked_runs(folder: Path) -> dict[str, str]:
    try:
        return json.loads((folder / _INDEX).read_text("utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise TrackingError(
            f"No se puede leer {_INDEX}: bórralo y repite track de cada evaluación."
        ) from error


def track_evaluation(tracker: RunTrackerPort, out: Path) -> tuple[str, str, bool]:
    """(evaluation hash, run id, whether it is new), after checking every file."""
    content, evaluation = read_manifest(out)
    files = [out / "manifest.json"]
    for name, expected in content["outputs"].items():
        if name.startswith(PREFIX):
            continue
        try:
            data = (out / name).read_bytes()
        except OSError as error:
            raise TrackingError("Faltan reportes: repite la evaluación.") from error
        if sha256(data) != expected:
            raise TrackingError(
                "Los reportes no coinciden con su hash: repite la evaluación."
            )
        files.append(out / name)
    run_id, new = tracker.log(
        EvaluationRun(evaluation, _params(content), _metrics(content), files)
    )
    return evaluation, run_id, new


def remember_run(folder: Path, evaluation: str, run_id: str) -> None:
    runs = tracked_runs(folder) | {evaluation: run_id}
    folder.mkdir(parents=True, exist_ok=True)
    partial = folder / f"{_INDEX}.tmp"
    partial.write_text(
        json.dumps(runs, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    partial.replace(folder / _INDEX)  # whole or not at all
