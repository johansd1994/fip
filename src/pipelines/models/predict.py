"""One fixture from the stored parameters, after checking that nothing moved."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from threadpoolctl import threadpool_limits

from src.application.ports import PHASE, TARGET, ModelRegistryPort, ModelVersion
from src.domain.feature_schema import FeatureSchema
from src.ml.baselines.contract import (
    Data,
    Match,
    Model,
    Prediction,
    predict_match,
)
from src.ml.boosting.models import BOOSTING
from src.ml.evaluation.calibration import apply_temperature
from src.ml.evaluation.walk import Block, build_blocks, default_models
from src.pipelines.manifest import sha256
from src.pipelines.models.artifacts import PREFIX, dataset_sha256, params_name
from src.pipelines.models.bundle import ArtifactError, content_sha256, open_bundle


class PredictionError(Exception):
    """The message is for the user and carries no data."""


@dataclass(frozen=True)
class Predicted:
    match: Match
    model: str
    block: str
    prediction: Prediction
    calibrated: tuple[float, ...] | None
    content: dict[str, Any]  # of the manifest it was served from
    champion: str = ""  # registered champion, even when it could not serve
    notice: str = ""  # why something other than the champion answered


def serving_models(data: Data) -> dict[str, Model]:
    """Every model whose stored parameters can predict."""
    return {
        **default_models(data),
        **{name: kind(data.features) for name, kind in BOOSTING.items()},
    }


def read_manifest(out: Path) -> tuple[dict[str, Any], str]:
    """The content of an evaluation's manifest and its verified hash."""
    try:
        manifest = json.loads((out / "manifest.json").read_text("utf-8"))
        content, expected = manifest["content"], manifest["content_sha256"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise PredictionError(
            "No hay una evaluación completa: ejecuta "
            "python -m src.pipelines.models.cli evaluate."
        ) from error
    if content_sha256(content) != expected:
        raise PredictionError("El manifest no coincide con su hash: repite evaluate.")
    return content, expected


def locate(data: Data, fixture_id: int) -> tuple[Match, Block]:
    match = next((m for m in data.matches if m.fixture_id == fixture_id), None)
    if match is None:
        raise PredictionError(
            "Partido desconocido: no es de liga en una temporada abierta."
        )
    block = next((b for b in build_blocks(data) if match in b.targets), None)
    if block is None:
        raise PredictionError(
            "Partido sin modelo entrenado: su mes no es un bloque de la evaluación."
        )
    return match, block


def predict_stored(
    models: Mapping[str, Model],
    stored: Mapping[str, Any],
    fallback: Mapping[str, Any],
    match: Match,
) -> tuple[Prediction, tuple[float, ...] | None]:
    """From two parameter files: the model's and M0's of the same block."""
    with threadpool_limits(limits=1):
        found = predict_match(
            models[stored["model"]],
            stored["params"],
            models["m0"],
            fallback["params"],
            match,
        )
    temperature = stored["temperature"]
    if temperature is None:
        return found, None
    scaled = apply_temperature(np.array([found.probabilities]), temperature)
    return found, tuple(map(float, scaled[0]))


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
    content, _ = read_manifest(out)
    if content["schema_sha256"] != schema.source_sha256 or content[
        "dataset_sha256"
    ] != dataset_sha256(data):
        raise PredictionError(
            "Los datos o las features cambiaron desde la evaluación: repite evaluate."
        )
    match, block = locate(data, fixture_id)
    name = model or content["decision"]["choice"]
    models = serving_models(data)
    if name not in models:
        raise PredictionError("Modelo desconocido.")
    if name not in content["hyperparameters"]:
        other = "evaluate-boosting" if name in BOOSTING else "evaluate"
        raise PredictionError(
            f"Esa evaluación no incluye el modelo {name}: usa --out y "
            f"--artifacts de {other}."
        )
    stored = _stored(artifacts, content, name, block.key)
    fallback = _stored(artifacts, content, "m0", block.key)
    found, calibrated = predict_stored(models, stored, fallback, match)
    return Predicted(match, name, block.key, found, calibrated, content)


def _champion_content(champion: ModelVersion) -> dict[str, Any]:
    """What the registry knows when the bundle cannot be trusted."""
    return {
        "feature_version": champion.feature_version,
        "dataset_sha256": champion.dataset_sha256,
        "model_source_sha256": champion.model_source_sha256,
        "git": {"commit": champion.code_revision, "dirty": False},
        "libraries": {},
    }


def _without_champion(
    data: Data, champion: ModelVersion, root: Path, match: Match, block: Block
) -> Predicted:
    """M0: the champion's stored parameters if they verify, refitted if not."""
    models = serving_models(data)
    try:
        bundle = open_bundle(root, champion)
        stored = bundle.json(params_name("m0", block.key))
        content, how = bundle.content, "el M0 guardado con él"
    except ArtifactError:
        with threadpool_limits(limits=1):
            params = models["m0"].fit(
                data.matches, block.targets, champion.fallback_hyperparameters
            )
        stored = {"model": "m0", "params": params, "temperature": None}
        content, how = _champion_content(champion), "M0 reajustado ahora"
    found, calibrated = predict_stored(models, stored, stored, match)
    notice = (
        f"AVISO: el artefacto del campeón {champion.version_id} falta o no coincide "
        f"con su hash; se usa {how}. Vuelve a registrar su evaluación."
    )
    return Predicted(
        match,
        "m0",
        block.key,
        found,
        calibrated,
        content,
        champion.version_id,
        notice,
    )


def predict_champion(
    data: Data,
    registry: ModelRegistryPort,
    schema: FeatureSchema,
    root: Path,
    fixture_id: int,
) -> Predicted:
    champion = registry.champion(TARGET, PHASE)
    if champion is None:
        raise PredictionError(
            "No hay un campeón registrado: ejecuta python -m "
            "src.pipelines.models.cli register y luego python -m "
            "src.pipelines.models.cli promote --version ID --reason TEXTO, o usa "
            "--model con --out y --artifacts."
        )
    if (
        champion.schema_sha256 != schema.source_sha256
        or champion.dataset_sha256 != dataset_sha256(data)
    ):
        raise PredictionError(
            "Los datos o las features cambiaron desde que se evaluó al campeón: "
            "repite la evaluación, regístrala y promuévela."
        )
    match, block = locate(data, fixture_id)
    name = champion.family
    try:
        bundle = open_bundle(root, champion)
        bundle.verify()
        stored = bundle.json(params_name(name, block.key))
        fallback = bundle.json(params_name("m0", block.key))
    except ArtifactError:
        return _without_champion(data, champion, root, match, block)
    found, calibrated = predict_stored(serving_models(data), stored, fallback, match)
    return Predicted(
        match,
        name,
        block.key,
        found,
        calibrated,
        bundle.content,
        champion.version_id,
    )
