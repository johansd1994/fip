"""The files of one evaluation: predictions, parameters and their hashes."""

import csv
import io
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from src.analytics.cohort import COHORT
from src.config.settings import ROOT
from src.ml.baselines.contract import OUTCOMES, Data
from src.ml.evaluation.walk import Block, Evaluation
from src.pipelines.manifest import sha256

NUMERIC_LIBRARIES = ("numpy", "scipy", "scikit-learn")  # can move a prediction
PREFIX = "artifacts/"  # manifest names of the files under the artifacts folder
# The code that turns stored data and parameters into a prediction.
MODEL_SOURCES = (
    "src/ml/**/*.py",
    "src/domain/features.py",
    "src/pipelines/models/data.py",
)
_COLUMNS = (
    "model",
    "block",
    "fixture_id",
    "league",
    "season",
    "kickoff",
    "cutoff",
    "p_home",
    "p_draw",
    "p_away",
    "cal_home",
    "cal_draw",
    "cal_away",
    "expected_home",
    "expected_away",
    "omitted",
    "flags",
    "result",
)


def params_name(model: str, block: str) -> str:
    return f"params/{model}/{block}.json"


def source_sha256(patterns: Sequence[str], root: Path = ROOT) -> str:
    """Of the files the patterns match, whatever their line endings."""
    paths = sorted(
        {path for pattern in patterns for path in root.glob(pattern)},
        key=lambda p: p.relative_to(root).as_posix(),
    )
    return sha256(
        json.dumps(
            [
                [
                    path.relative_to(root).as_posix(),
                    sha256(path.read_bytes().replace(b"\r\n", b"\n")),
                ]
                for path in paths
            ]
        )
    )


def model_source_sha256(root: Path = ROOT) -> str:
    return source_sha256(MODEL_SOURCES, root)


def dataset_sha256(data: Data) -> str:
    """Everything a model can read of a match, in order."""
    rows = [
        [
            m.fixture_id,
            m.league,
            m.season,
            m.home,
            m.away,
            m.kickoff.isoformat(),
            m.cutoff.isoformat(),
            None if m.known_at is None else m.known_at.isoformat(),
            m.goals_home,
            m.goals_away,
            m.new_team,
            m.input_hash,
            dict(m.features),
        ]
        for m in data.matches
    ]
    return sha256(json.dumps([COHORT.provider, rows], sort_keys=True))


def _predictions(data: Data, blocks: Sequence[Block], result: Evaluation) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(_COLUMNS)
    for name in result.predictions:
        for block in blocks:
            for match in block.targets:
                found = result.predictions[name][match.fixture_id]
                calibrated = result.calibrated[name].get(match.fixture_id)
                outcome = match.outcome
                writer.writerow(
                    [
                        name,
                        block.key,
                        match.fixture_id,
                        match.league,
                        match.season,
                        match.kickoff.isoformat(),
                        match.cutoff.isoformat(),
                        *map(repr, found.probabilities),
                        *(map(repr, calibrated) if calibrated else ("", "", "")),
                        *(map(repr, found.goals) if found.goals else ("", "")),
                        "" if found.omitted is None else repr(found.omitted),
                        " ".join(found.flags),
                        "" if outcome is None else OUTCOMES[outcome],
                    ]
                )
    return buffer.getvalue().encode("utf-8")


def artifact_files(
    data: Data, blocks: Sequence[Block], result: Evaluation
) -> dict[str, bytes]:
    files = {"predictions.csv": _predictions(data, blocks, result)}
    for name in result.predictions:
        for block in blocks:
            stored: dict[str, Any] = {
                "model": name,
                "block": block.key,
                "hyperparameters": result.hyperparameters[name],
                "temperature": result.temperatures[name].get(block.key),
                "params": result.params[name][block.key],
            }
            files[params_name(name, block.key)] = (
                json.dumps(stored, sort_keys=True, allow_nan=False) + "\n"
            ).encode("utf-8")
    return files
