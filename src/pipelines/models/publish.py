"""Publish the predictions of the final evaluation. Reads files: trains nothing,
opens no season and never repeats the evaluation."""

import csv
import io
import json
from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from src.application.model_registry import RegistryError
from src.application.ports import (
    ModelRegistryPort,
    ModelVersion,
    OpeningLedgerPort,
    PredictionStorePort,
    Publication,
    PublishedPrediction,
)
from src.application.queries.predictions import SPLIT_OF_BLOCK
from src.ml.baselines.score_matrix import clip_rho, outcome_probabilities, score_matrix
from src.pipelines.manifest import sha256
from src.pipelines.models.artifacts import PREFIX, params_name
from src.pipelines.models.bundle import ArtifactError, content_sha256, open_bundle

_CSV = "predictions.csv"
_AGREEMENT = 1e-12


def _manifest(out: Path) -> tuple[dict[str, Any], str]:
    try:
        manifest = json.loads((out / "manifest.json").read_text("utf-8"))
        content, expected = manifest["content"], manifest["content_sha256"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RegistryError(
            f"No hay una evaluación final completa en {out}."
        ) from error
    if content_sha256(content) != expected:
        raise RegistryError("El manifest no coincide con su hash: no se publica.")
    return content, expected


def _verified(artifacts: Path, outputs: Mapping[str, str], name: str) -> bytes:
    try:
        data = (artifacts / name).read_bytes()
    except OSError as error:
        raise RegistryError(f"Falta {name}: no se publica.") from error
    if sha256(data) != outputs.get(PREFIX + name):
        raise RegistryError(f"{name} no coincide con el manifest: no se publica.")
    return data


def _registered_files(
    registry: ModelRegistryPort, root: Path, setup: Mapping[str, Any]
) -> dict[str, dict[str, str]]:
    """The file hashes of each frozen version's artefact, checked against the
    registry."""
    known: dict[str, ModelVersion] = {v.version_id: v for v in registry.versions()}
    found = {}
    for wanted in setup.values():
        version = known.get(wanted["version_id"])
        if version is None or version.artifact_sha256 != wanted["artifact_sha256"]:
            raise RegistryError(
                f"{wanted['version_id']} no está registrada como en la evaluación "
                "final: no se publica."
            )
        try:
            found[version.version_id] = open_bundle(root, version).content["files"]
        except ArtifactError as error:
            raise RegistryError(
                f"El artefacto de {version.version_id} falta o no coincide con su "
                "hash: no se publica."
            ) from error
    return found


def _score_grid(
    row: Mapping[str, str], params: bytes, goals: tuple[float, float]
) -> tuple[float, list[list[float]], float]:
    """(rho, matrix, tail) of a matrix model, only if they give its probabilities."""
    league = json.loads(params)["params"]["leagues"][row["league"]]
    rho = clip_rho(league.get("rho", 0.0), *goals)
    matrix, tail = score_matrix(*goals, rho)
    served = (float(row[k]) for k in ("p_home", "p_draw", "p_away"))
    pairs = zip(outcome_probabilities(matrix), served, strict=True)
    if any(abs(found - stored) > _AGREEMENT for found, stored in pairs):
        raise RegistryError(
            f"La matriz del partido {row['fixture_id']} no da sus probabilidades: "
            "no se publica."
        )
    return rho, matrix.tolist(), tail


def publish_evaluation(
    registry: ModelRegistryPort,
    ledger: OpeningLedgerPort,
    store: PredictionStorePort,
    out: Path,
    artifacts: Path,
    registry_root: Path,
    *,
    write: bool,
) -> Publication:
    content, evaluation = _manifest(out)
    finished = [
        o.content_sha256 for o in ledger.history(content["season"]) if o.content_sha256
    ]
    if not finished or finished[-1] != evaluation:
        raise RegistryError(
            "La evaluación no es la última corrida terminada que registra "
            "ml.season_opening_results: no se publica."
        )
    outputs, setup = content["outputs"], content["setup"]["versions"]
    predictions = _verified(artifacts, outputs, _CSV).decode("utf-8")
    registered = _registered_files(registry, registry_root, setup)
    params: dict[str, bytes] = {}
    rows = []
    for row in csv.DictReader(io.StringIO(predictions, newline="")):
        if row["block"].split("-", 1)[0] not in SPLIT_OF_BLOCK:
            continue  # January to June 2023 chose the hyperparameters: never published
        version_id = setup[row["model"]]["version_id"]
        name = params_name(row["model"], row["block"])
        if name not in params:
            params[name] = _verified(artifacts, outputs, name)
        signed = sha256(params[name])
        goals = rho = matrix = tail = None
        if row["expected_home"]:
            goals = (float(row["expected_home"]), float(row["expected_away"]))
        if row["omitted"]:  # only the models with a score matrix record it
            assert goals is not None  # a matrix comes from expected goals
            rho, matrix, tail = _score_grid(row, params[name], goals)
        rows.append(
            PublishedPrediction(
                fixture_id=int(row["fixture_id"]),
                league=row["league"],
                season=row["season"],
                version_id=version_id,
                cutoff_at=datetime.fromisoformat(row["cutoff"]),
                kickoff_at=datetime.fromisoformat(row["kickoff"]),
                probabilities=(
                    float(row["p_home"]),
                    float(row["p_draw"]),
                    float(row["p_away"]),
                ),
                expected_goals=goals,
                rho=rho,
                matrix=matrix,
                tail=tail,
                warnings=tuple(row["flags"].split()),
                block=row["block"],
                params_sha256=signed,
                from_registered_artifact=registered[version_id].get(name) == signed,
                evaluation_sha256=evaluation,
            )
        )
    new = store.publish(rows, write=write)
    return Publication(dict(Counter(r.version_id for r in rows)), new)
