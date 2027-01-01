"""In-play model commands: composition root. Only register --write writes."""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from time import perf_counter
from typing import Any

from sqlalchemy import Engine

from src.adapters.db.eda_queries import read_only
from src.adapters.db.in_play_queries import read_forecasts
from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.providers.dataset_files import DatasetError
from src.adapters.providers.eleven_footy_events import Timelines
from src.application.model_registry import RegistryError
from src.config.datasets import DatasetConfigError, load_datasets
from src.config.settings import ROOT, Settings, get_settings
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)
from src.pipelines.in_play.data import load_timelines
from src.pipelines.in_play.evaluate import EVALUATION_SEASON, Case, evaluate
from src.pipelines.in_play.fit import CONTRAST_SEASON, FIT_SEASONS, fit
from src.pipelines.in_play.register import candidate
from src.pipelines.in_play.report import rounded, write
from src.pipelines.manifest import sha256
from src.pipelines.models.artifacts import source_sha256

# Derived numbers only, no provider rows: tracked, so production can read it.
MODEL_PATH = ROOT / "configs" / "in_play.json"
# The stored walk-forward forecasts of 2023/24 (docs/ml/04-in-play.md).
GOALS_VERSION = "m3-51a3e9a9f730"
CHAMPION_VERSION = "m1-51a3e9a9f730"
# What the fitted numbers depend on.
_CODE = (
    "src/domain/in_play.py",
    "src/adapters/providers/eleven_footy_events.py",
    "src/pipelines/in_play/data.py",
    "src/pipelines/in_play/fit.py",
    "src/analytics/stats.py",  # seed and replicates of the intervals
    "src/pipelines/cards/report.py",  # the rounding
)


def _dumps(content: Mapping[str, Any]) -> str:
    return json.dumps(content, indent=1, sort_keys=True) + "\n"


def version_of(content: Mapping[str, Any]) -> str:
    return f"in_play-{sha256(_dumps(content))[:12]}"


def model_artifact(
    found: Timelines, sources: Mapping[str, str], code_sha256: str
) -> dict[str, Any]:
    """The versioned model: the fit and what identifies its inputs."""
    matches = [m for m in found.matches if m.season in FIT_SEASONS]
    contrast = [m for m in found.matches if m.season == CONTRAST_SEASON]
    content = rounded(
        fit(matches, contrast)
        | {
            "sources": dict(sources),
            "code_sha256": code_sha256,
            # Over every season read, the contrast one included.
            "discarded": dict(Counter(found.discarded.values())),
            "ignored": dict(found.ignored),
        }
    )
    return {"version": version_of(content)} | content


def build_cases(
    rows: Sequence[Mapping[str, Any]], found: Timelines
) -> tuple[list[Case], dict[str, int]]:
    """Each stored forecast with its events, or the reason it has none."""
    matches = {str(m.match_id): m for m in found.matches}
    discarded = {str(k): v for k, v in found.discarded.items()}
    cases: list[Case] = []
    left: Counter = Counter()
    for row in rows:
        match = matches.get(row["match_id"])
        probabilities = [row[f"champion_{s}"] for s in ("home", "draw", "away")]
        if row["match_id"] is None:
            left["unmapped"] += 1
        elif row["match_id"] in discarded:
            left[discarded[row["match_id"]]] += 1
        elif match is None:
            left["not_in_the_events"] += 1
        elif (match.final.home, match.final.away) != (row["ft_home"], row["ft_away"]):
            left["score_contradiction"] += 1
        elif None in probabilities or row["expected_home"] is None:
            left["missing_forecast"] += 1
        else:
            cases.append(
                Case(
                    row["fixture_id"],
                    row["league"],
                    match,
                    (row["expected_home"], row["expected_away"]),
                    (probabilities[0], probabilities[1], probabilities[2]),
                    (row["m3_home"], row["m3_draw"], row["m3_away"]),
                )
            )
    return cases, dict(left)


def _read(seasons: Collection[int]) -> tuple[Timelines, dict[str, str]]:
    return load_timelines(load_datasets().eleven_footy, seasons)


def _fit(out: Path) -> int:
    start = perf_counter()
    found, sources = _read((*FIT_SEASONS, CONTRAST_SEASON))
    model = model_artifact(found, sources, source_sha256(_CODE))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_dumps(model), encoding="utf-8", newline="\n")
    factors = {k: v["value"] for k, v in model["factors"].items()}
    print(
        f"{model['version']} en {out}. Partidos {model['matches']}, descartados "
        f"{model['discarded']}. Factores {factors}. "
        f"Tiempo: {perf_counter() - start:.0f} s."
    )
    return EXIT_OK


def _evaluate(
    engine: Engine, model: Mapping[str, Any], found: Timelines, out: Path, start: float
) -> int:
    with read_only(engine) as connection:
        rows = read_forecasts(connection, GOALS_VERSION, CHAMPION_VERSION)
    cases, left = build_cases(rows, found)
    if not cases:
        print_error("No hay partidos de 2023/24 con pronóstico y eventos.")
        return EXIT_FAILED
    report = {
        "model_version": model["version"],
        "goals_version": GOALS_VERSION,
        "champion_version": CHAMPION_VERSION,
        "season": EVALUATION_SEASON,
        "data_sha256": sha256(json.dumps(rows, sort_keys=True, default=str)),
        "cases": {"forecasts": len(rows), "evaluated": len(cases), "left_out": left},
    } | evaluate(model, cases)
    write(report, out)
    print(
        f"Validación en {out}. Regla 1: {report['rule1']['accepted']}. "
        f"Regla 2: {report['rule2']['accepted']}. "
        f"Tiempo: {perf_counter() - start:.0f} s."
    )
    return EXIT_OK


def load_model(path: Path = MODEL_PATH) -> dict[str, Any]:
    """The versioned model, refused if other code fitted it or it was changed."""
    try:
        model = json.loads(path.read_text(encoding="utf-8"))
        stale = model["code_sha256"] != source_sha256(_CODE)
        content = {k: v for k, v in model.items() if k != "version"}
        changed = model["version"] != version_of(content)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RegistryError("No se puede leer el modelo: ejecuta fit.") from error
    if stale:
        raise RegistryError("El modelo es de otro código: ejecuta fit de nuevo.")
    if changed:
        raise RegistryError("El modelo no coincide con su versión: ejecuta fit.")
    return model


def _register(
    engine: Engine, model: Mapping[str, Any], evaluation: Path, write_it: bool
) -> int:
    registry = PostgresModelRegistry(engine)
    try:
        found, metrics = candidate(model, evaluation)
        version = found.version_id
        before = {v.version_id: v for v in registry.versions()}.get(version)
        if before:
            if (before.evaluation_sha256, before.artifact_sha256) != (
                found.evaluation_sha256,
                found.artifact_sha256,
            ):
                raise RegistryError(
                    f"{version} ya está registrada con otro artefacto: no se cambia."
                )
            print(f"{version} ya estaba registrada: no hay nada que hacer.")
        elif not write_it:
            print(
                f"{version} se registraría como candidata en fase in_play. "
                "No se escribió nada: añade --write."
            )
        else:
            registry.add([(found, metrics)])
            print(f"{version} registrada como candidata en fase in_play.")
    except RegistryError as error:
        print_error(str(error))
        return EXIT_FAILED
    return EXIT_OK


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.in_play.cli",
        description="Predicción en vivo con expulsiones.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("fit", help="Ajusta de 2010/11 a 2021/22.")
    command.add_argument("--out", type=Path, default=MODEL_PATH)
    command = commands.add_parser("evaluate", help="Valida en 2023/24.")
    command.add_argument("--model", type=Path, default=MODEL_PATH)
    command.add_argument("--out", type=Path, default=ROOT / "artifacts" / "in_play")
    command = commands.add_parser("register", help="Da de alta la versión validada.")
    command.add_argument("--model", type=Path, default=MODEL_PATH)
    command.add_argument(
        "--evaluation",
        type=Path,
        default=ROOT / "artifacts" / "in_play" / "evaluation.json",
    )
    command.add_argument("--write", action="store_true", help="Escribe en la base.")
    args = parser.parse_args(argv)
    try:
        if args.command == "fit":
            return _fit(args.out)
        try:
            model = load_model(args.model)
        except RegistryError as error:
            print_error(str(error))
            return EXIT_FAILED
        try:
            settings = settings or get_settings()
        except Exception:  # validation errors can echo configured values
            print_error(CONFIG_ERROR)
            return EXIT_CONFIG
        if args.command == "register":
            return run_with_engine(
                settings,
                lambda engine: _register(engine, model, args.evaluation, args.write),
            )
        start = perf_counter()
        # Before the database: its errors name the file at fault.
        found, sources = _read((EVALUATION_SEASON,))
        if sources != model["sources"]:
            print_error("El ajuste usó otros archivos: ejecuta fit de nuevo.")
            return EXIT_FAILED
        return run_with_engine(
            settings,
            lambda engine: _evaluate(engine, model, found, args.out, start),
        )
    except (DatasetError, DatasetConfigError) as error:
        print_error(str(error))
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
