"""Turn a finished evaluation into registered versions, and check one."""

import csv
import io
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.application.model_registry import RegistryError
from src.application.ports import ModelMetric, ModelRegistryPort, ModelVersion
from src.domain.feature_schema import FeatureSchema
from src.ml.baselines.contract import Data
from src.ml.boosting.models import BOOSTING
from src.pipelines.manifest import sha256
from src.pipelines.models.artifacts import PREFIX, dataset_sha256, params_name
from src.pipelines.models.bundle import (
    SAMPLES,
    ArtifactError,
    content_sha256,
    discard,
    is_intact,
    open_bundle,
    write_bundle,
)
from src.pipelines.models.predict import (
    PredictionError,
    predict_stored,
    read_manifest,
    serving_models,
)

_SPLIT = "validation"  # the comparison blocks of the evaluation
_SHARES = ("p_home", "p_draw", "p_away")
_CALIBRATED = ("cal_home", "cal_draw", "cal_away")
_GOALS = ("expected_home", "expected_away")


def decision_models(content: Mapping[str, Any]) -> list[str]:
    """What the decision rule compared, plus M0: never the ablation."""
    steps = content["decision"]["steps"]
    found = {"m0"} | {s["candidate"] for s in steps} | {s["current"] for s in steps}
    return sorted(found)


def _verified(artifacts: Path, content: Mapping[str, Any]) -> dict[str, bytes]:
    """Every file the evaluation wrote there, matching its manifest."""
    files = {}
    for key, expected in content["outputs"].items():
        if not key.startswith(PREFIX):
            continue
        name = key.removeprefix(PREFIX)
        try:
            data = (artifacts / name).read_bytes()
        except OSError as error:
            raise RegistryError("Faltan artefactos: repite la evaluación.") from error
        if sha256(data) != expected:
            raise RegistryError(
                "Los artefactos no coinciden con su hash: repite la evaluación."
            )
        files[name] = data
    return files


def _samples(predictions: bytes, names: set[str]) -> list[dict[str, Any]]:
    """First, middle and last prediction of every block: a fixed parity sample."""
    blocks: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in csv.DictReader(io.StringIO(predictions.decode("utf-8"), newline="")):
        if row["model"] in names:
            blocks.setdefault((row["model"], row["block"]), []).append(row)
    found = []
    for (model, block), rows in sorted(blocks.items()):
        for index in sorted({0, len(rows) // 2, len(rows) - 1}):
            row = rows[index]
            found.append(
                {
                    "model": model,
                    "block": block,
                    "fixture_id": int(row["fixture_id"]),
                    "probabilities": [row[c] for c in _SHARES],
                    "calibrated": [row[c] for c in _CALIBRATED],
                    "goals": [row[c] for c in _GOALS],
                    "flags": row["flags"],
                }
            )
    return found


def _bundle(
    name: str,
    content: Mapping[str, Any],
    evaluation: str,
    stored: Mapping[str, bytes],
) -> tuple[dict[str, Any], dict[str, bytes]]:
    names = {name, "m0"}
    files = {
        path: data
        for path, data in stored.items()
        if path.startswith(tuple(f"params/{n}/" for n in names))
    }
    samples = _samples(stored["predictions.csv"], names)
    files[SAMPLES] = (json.dumps(samples, sort_keys=True) + "\n").encode("utf-8")
    manifest = {
        "model": name,
        "evaluation_sha256": evaluation,
        **{
            key: content[key]
            for key in (
                "feature_version",
                "schema_sha256",
                "dataset_sha256",
                "model_source_sha256",
                "git",
                "libraries",
            )
        },
        "files": {path: sha256(data) for path, data in files.items()},
    }
    return manifest, files


def _discard_unstored(registry: ModelRegistryPort, folders: list[Path]) -> None:
    """The rows may be stored although the call failed: their folders stay."""
    try:
        stored = {v.version_id for v in registry.versions()}
    except Exception:  # nobody can tell, and a spare folder harms nothing
        return
    for folder in folders:
        if folder.name not in stored:
            discard(folder)


def register_evaluation(
    registry: ModelRegistryPort,
    out: Path,
    artifacts: Path,
    root: Path,
    *,
    model: str | None = None,
    runs: Mapping[str, str] | None = None,
) -> list[tuple[str, bool]]:
    """All the versions or none. Returns (version id, whether it is new)."""
    content, evaluation = read_manifest(out)
    if content["git"]["dirty"] is not False:
        raise RegistryError(
            "La evaluación se hizo con cambios sin commit: haz commit, repítela y "
            "regístrala."
        )
    if "metrics" not in content:
        boosted = set(BOOSTING) & set(content["hyperparameters"])
        raise RegistryError(
            "La evaluación es de una versión anterior y no guarda sus métricas: "
            f"repite {'evaluate-boosting' if boosted else 'evaluate'}."
        )
    allowed = decision_models(content)
    if model is not None and model not in allowed:
        raise RegistryError(
            f"De esta evaluación sólo se registran: {', '.join(allowed)}."
        )
    stored = _verified(artifacts, content)
    known = {v.version_id: v for v in registry.versions()}
    bundles, entries = [], []
    for name in [model] if model else allowed:
        version_id = f"{name}-{evaluation[:12]}"
        manifest, files = _bundle(name, content, evaluation, stored)
        signed = content_sha256(manifest)
        before = known.get(version_id)
        if before and (before.evaluation_sha256, before.artifact_sha256) != (
            evaluation,
            signed,
        ):
            raise RegistryError(
                f"{version_id} ya está registrada con otro artefacto: no se cambia."
            )
        metrics = [
            ModelMetric(_SPLIT, **{k: v for k, v in row.items() if k != "model"})
            for row in content["metrics"]
            if row["model"] == name
        ]
        found = ModelVersion(
            version_id=version_id,
            family=name,
            hyperparameters=content["hyperparameters"][name],
            fallback_hyperparameters=content["hyperparameters"]["m0"],
            chosen_by_rule=content["decision"]["choice"] == name,
            feature_version=content["feature_version"],
            schema_sha256=content["schema_sha256"],
            dataset_sha256=content["dataset_sha256"],
            model_source_sha256=content["model_source_sha256"],
            evaluation_sha256=evaluation,
            artifact_path=version_id,
            artifact_sha256=signed,
            code_revision=str(content["git"]["commit"]),
            mlflow_run_id=(runs or {}).get(evaluation),
        )
        entries.append((found, metrics))
        # Never rewrite a healthy bundle: the champion may be serving from it.
        if not is_intact(root, found):
            bundles.append((root / version_id, manifest, files))
    # Only folders this call creates are removed if it fails.
    created = [folder for folder, _, _ in bundles if not folder.exists()]
    try:
        for folder, manifest, files in bundles:
            write_bundle(folder, manifest, files)
        new = set(registry.add(entries))
    except BaseException:
        _discard_unstored(registry, created)
        raise
    return [(v.version_id, v.version_id in new) for v, _ in entries]


def check_version(
    version: ModelVersion, data: Data, schema: FeatureSchema, root: Path
) -> None:
    """Raise unless the registered files can serve the current data exactly."""
    try:
        bundle = open_bundle(root, version)
        bundle.verify()
    except ArtifactError as error:
        raise RegistryError(
            "El artefacto falta o no coincide con su hash: vuelve a registrar la "
            "evaluación."
        ) from error
    if version.schema_sha256 != schema.source_sha256:
        raise RegistryError("El esquema de features cambió desde la evaluación.")
    if version.dataset_sha256 != dataset_sha256(data):
        raise RegistryError(
            "Los datos cambiaron desde la evaluación: repítela, regístrala y "
            "promueve una de sus versiones (también sirve en vez de rollback)."
        )
    models = serving_models(data)
    matches = {m.fixture_id: m for m in data.matches}
    loaded: dict[tuple[str, str], Any] = {}

    def params(model: str, block: str) -> Any:
        if (model, block) not in loaded:
            loaded[model, block] = bundle.json(params_name(model, block))
        return loaded[model, block]

    for sample in bundle.json(SAMPLES):
        model, block = sample["model"], sample["block"]
        try:
            found, calibrated = predict_stored(
                models,
                params(model, block),
                params("m0", block),
                matches[sample["fixture_id"]],
            )
        except (ArtifactError, KeyError, PredictionError) as error:
            raise RegistryError("El artefacto está incompleto.") from error
        served = (
            [repr(p) for p in found.probabilities],
            [repr(p) for p in calibrated] if calibrated else ["", "", ""],
            [repr(g) for g in found.goals] if found.goals else ["", ""],
            " ".join(found.flags),
        )
        expected = tuple(
            sample[key] for key in ("probabilities", "calibrated", "goals", "flags")
        )
        if served != expected:
            raise RegistryError(
                "El modelo cargado no reproduce las predicciones de su evaluación."
            )
