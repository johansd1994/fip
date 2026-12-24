"""One fixture from the stored parameters, after checking that nothing moved."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from src.domain.feature_schema import FeatureSchema
from src.ml.baselines.contract import Data, Match, Prediction, predict_match
from src.ml.evaluation.calibration import apply_temperature
from src.ml.evaluation.walk import build_blocks, default_models
from src.pipelines.manifest import sha256
from src.pipelines.models.artifacts import PREFIX, dataset_sha256, params_name


class PredictionError(Exception):
    """The message is for the user and carries no data."""


@dataclass(frozen=True)
class Predicted:
    match: Match
    model: str
    block: str
    prediction: Prediction
    calibrated: tuple[float, ...] | None
    content: dict[str, Any]  # of the manifest


def _manifest(out: Path) -> dict[str, Any]:
    try:
        manifest = json.loads((out / "manifest.json").read_text("utf-8"))
        content, expected = manifest["content"], manifest["content_sha256"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise PredictionError(
            "No hay una evaluación completa: ejecuta "
            "python -m src.pipelines.models.cli evaluate."
        ) from error
    if sha256(json.dumps(content, sort_keys=True)) != expected:
        raise PredictionError("El manifest no coincide con su hash: repite evaluate.")
    return content


def version_warnings(
    content: Mapping[str, Any],
    git: Mapping[str, Any],
    libraries: Mapping[str, str],
    source: str,
) -> list[str]:
    """Stored parameters read by other code or libraries may predict differently."""
    found = []
    before = content.get("model_source_sha256")
    if before is None:
        found.append(
            "la evaluación no guardó el hash del código de los modelos "
            "(es de una versión anterior)"
        )
    elif before != source:
        found.append("el código de los modelos cambió desde la evaluación")
    if content["git"]["dirty"]:
        found.append("la evaluación se hizo con cambios sin commit")
    if git["dirty"]:
        found.append("hay cambios sin commit en el árbol actual")
    for name, now in libraries.items():
        before = content["libraries"].get(name)
        if before != now:
            found.append(
                f"otra versión de {name} ({before} en la evaluación, {now} ahora)"
            )
    return found


def _stored(artifacts: Path, content: dict, model: str, block: str) -> dict:
    name = params_name(model, block)
    try:
        data = (artifacts / name).read_bytes()
    except OSError as error:
        raise PredictionError("Faltan parámetros: repite evaluate.") from error
    if sha256(data) != content["outputs"].get(PREFIX + name):
        raise PredictionError(
            "Los parámetros no coinciden con su hash: repite evaluate."
        )
    return json.loads(data)


def predict_fixture(
    data: Data,
    out: Path,
    artifacts: Path,
    schema: FeatureSchema,
    fixture_id: int,
    model: str | None = None,
) -> Predicted:
    content = _manifest(out)
    if content["schema_sha256"] != schema.source_sha256 or content[
        "dataset_sha256"
    ] != dataset_sha256(data):
        raise PredictionError(
            "Los datos o las features cambiaron desde la evaluación: repite evaluate."
        )
    match = next((m for m in data.matches if m.fixture_id == fixture_id), None)
    if match is None:
        raise PredictionError(
            "Partido desconocido: no es de liga en una temporada abierta."
        )
    block = next(
        (b.key for b in build_blocks(data) if match in b.targets),
        None,
    )
    if block is None:
        raise PredictionError(
            "Partido sin modelo entrenado: su mes no es un bloque de la evaluación."
        )
    name = model or content["decision"]["choice"]
    models = default_models(data)
    if name not in models:
        raise PredictionError("Modelo desconocido.")
    stored = _stored(artifacts, content, name, block)
    fallback = _stored(artifacts, content, "m0", block)
    found = predict_match(
        models[name], stored["params"], models["m0"], fallback["params"], match
    )
    temperature = stored["temperature"]
    calibrated = None
    if temperature is not None:
        scaled = apply_temperature(np.array([found.probabilities]), temperature)
        calibrated = tuple(map(float, scaled[0]))
    return Predicted(match, name, block, found, calibrated, content)
