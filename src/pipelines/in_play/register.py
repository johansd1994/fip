"""The in-play model as a candidate of the registry (docs/ml/04-in-play.md)."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.application.model_registry import RegistryError
from src.application.ports import IN_PLAY_PHASE, ModelMetric, ModelVersion
from src.pipelines.manifest import git_state
from src.pipelines.models.bundle import content_sha256

_ARTIFACT = "configs/in_play.json"  # relative to the repository


def _metric(segment: str, loss: Mapping[str, Any]) -> ModelMetric:
    values = (loss["value"], loss["n"], loss["low"], loss["high"])
    return ModelMetric("validation", segment, "log_loss", *values)


def candidate(
    model: Mapping[str, Any], evaluation: Path
) -> tuple[ModelVersion, list[ModelMetric]]:
    """Only a version whose own evaluation accepted both rules.

    The mean over five minutes is not comparable with a pre-match LogLoss, so the
    metrics are stored by minute and never as the segment "all".
    """
    try:
        report = json.loads(evaluation.read_text(encoding="utf-8"))
        measured = report["model_version"]
        accepted = (report["rule1"]["accepted"], report["rule2"]["accepted"])
        metrics = [
            _metric(f"minute_{minute}", found["loss"]["in_play"])
            for minute, found in report["rule1"]["by_minute"].items()
        ]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RegistryError(
            "No se puede leer la evaluación: ejecuta evaluate."
        ) from error
    if measured != model["version"]:
        raise RegistryError("La evaluación es de otra versión: ejecuta evaluate.")
    if accepted != (True, True):
        raise RegistryError(
            "La evaluación no aceptó las dos reglas: el modelo no se registra."
        )
    found = ModelVersion(
        version_id=model["version"],
        family=IN_PLAY_PHASE,
        phase=IN_PLAY_PHASE,
        hyperparameters={"factors": model["factors"]},
        fallback_hyperparameters={},  # without its inputs there is no prediction
        chosen_by_rule=True,
        feature_version="in_play-1",
        schema_sha256=content_sha256({"fields": sorted(model)}),
        dataset_sha256=content_sha256(model["sources"]),
        model_source_sha256=model["code_sha256"],
        evaluation_sha256=content_sha256(report),
        artifact_path=_ARTIFACT,
        artifact_sha256=content_sha256(model),
        code_revision=str(git_state()["commit"]),
    )
    return found, metrics
