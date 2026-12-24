"""Model commands: composition root."""

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
from sqlalchemy import Engine

from src.config.settings import ROOT, Settings, get_settings
from src.domain.feature_schema import SchemaViolation
from src.domain.features import FeatureLeak
from src.ml.baselines.score_matrix import score_matrix
from src.ml.evaluation.walk import ORDER, NotEnoughData
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)
from src.pipelines.features.build import load_schema
from src.pipelines.features.load import MetricsOutOfDate, StaleFeatures
from src.pipelines.manifest import git_state, library_versions
from src.pipelines.models.artifacts import NUMERIC_LIBRARIES, model_source_sha256
from src.pipelines.models.data import load_data
from src.pipelines.models.predict import (
    Predicted,
    PredictionError,
    predict_fixture,
    version_warnings,
)

TOP_SCORES = 5


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.models.cli",
        description="Modelos previos al partido (temporadas abiertas).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    evaluate = commands.add_parser("evaluate", help="Ajusta, compara y reporta.")
    predict = commands.add_parser("predict", help="Probabilidades de un partido.")
    predict.add_argument("--fixture-id", type=int, required=True)
    predict.add_argument("--model", choices=ORDER, help="Por defecto, el elegido.")
    boosting = commands.add_parser(
        "evaluate-boosting", help="Compara M5 y M6 con M1, con ablación."
    )
    for command, folder in (
        (evaluate, "models"),
        (predict, "models"),
        (boosting, "boosting"),
    ):
        command.add_argument(
            "--out", type=Path, default=ROOT / "reports" / "generated" / folder
        )
        command.add_argument(
            "--artifacts", type=Path, default=ROOT / "artifacts" / folder
        )
    return parser


def blocks_with_fallback(fallbacks: Sequence[Mapping[str, Any]]) -> int:
    """One block may hold several records: its failures and its total."""
    return len({(f["model"], f["block"]) for f in fallbacks})


def _evaluate(engine: Engine, out: Path, artifacts: Path) -> int:
    # Imported here so that predict does not need matplotlib.
    from src.pipelines.models.evaluate import write_evaluation

    schema = load_schema()
    manifest = write_evaluation(load_data(engine, schema), out, artifacts, schema)
    content = manifest["content"]
    print(
        f"Evaluación generada en {out}. Partidos comparados: "
        f"{content['n']['comparison']}. Elegido: {content['decision']['choice']}. "
        f"Bloques con reemplazos de M0: {blocks_with_fallback(content['fallbacks'])}. "
        f"Hash del contenido: {manifest['content_sha256']}."
    )
    return EXIT_OK


def _evaluate_boosting(engine: Engine, out: Path, artifacts: Path) -> int:
    from src.pipelines.models.boosting import write_boosting

    schema = load_schema()
    start = perf_counter()
    manifest = write_boosting(load_data(engine, schema), out, artifacts, schema)
    content = manifest["content"]
    print(
        f"Comparación de boosting generada en {out}. Partidos comparados: "
        f"{content['n']['comparison']}. Elegido: {content['decision']['choice']}. "
        f"Bloques con reemplazos de M0: {blocks_with_fallback(content['fallbacks'])}. "
        f"Tiempo total: {perf_counter() - start:.0f} s. "
        f"Hash del contenido: {manifest['content_sha256']}."
    )
    return EXIT_OK


def _shares(probabilities: Sequence[float]) -> str:
    return ", ".join(
        f"{name} {value:.6f}"
        for name, value in zip(
            ("local", "empate", "visitante"), probabilities, strict=True
        )
    )


def _describe(found: Predicted) -> str:
    match, prediction, content = found.match, found.prediction, found.content
    lines = [
        f"Partido {match.fixture_id}. Modelo: {found.model}. Bloque: {found.block}.",
        f"Corte: {match.cutoff.isoformat()} (inicio {match.kickoff.isoformat()}).",
        f"Versiones: features {content['feature_version']}, dataset "
        f"{content['dataset_sha256'][:12]}, commit "
        f"{str(content['git']['commit'])[:12]}.",
        f"Probabilidades: {_shares(prediction.probabilities)}.",
        "Calibradas (secundarias): "
        + (_shares(found.calibrated) if found.calibrated else "no aplica")
        + ".",
        f"Avisos: {', '.join(prediction.flags) or 'ninguno'}.",
    ]
    changed = version_warnings(
        content,
        git_state(),
        library_versions(NUMERIC_LIBRARIES),
        model_source_sha256(),
    )
    if changed:
        lines.append(
            f"Aviso de versión: {'; '.join(changed)}. Repite evaluate para "
            "actualizar la evaluación."
        )
    if prediction.goals:
        lines.append(
            "Goles esperados: local {:.3f}, visitante {:.3f}.".format(*prediction.goals)
        )
    if prediction.goals and prediction.rho is not None:
        matrix, omitted = score_matrix(*prediction.goals, prediction.rho)
        best = np.argsort(-matrix, axis=None, kind="stable")[:TOP_SCORES]
        scores = ", ".join(
            "{}-{} {:.4f}".format(*np.unravel_index(i, matrix.shape), matrix.flat[i])
            for i in best
        )
        lines += [
            f"Marcadores más probables: {scores}.",
            f"Masa omitida de la matriz: {omitted:.2e}.",
        ]
    else:
        lines.append("Marcadores: este modelo no da matriz de marcadores.")
    return "\n".join(lines)


def _predict(engine: Engine, args: argparse.Namespace) -> int:
    schema = load_schema()
    found = predict_fixture(
        load_data(engine, schema),
        args.out,
        args.artifacts,
        schema,
        args.fixture_id,
        args.model,
    )
    print(_describe(found))
    return EXIT_OK


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = settings or get_settings()
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG

    def action(engine: Engine) -> int:
        try:
            if args.command == "evaluate":
                return _evaluate(engine, args.out, args.artifacts)
            if args.command == "evaluate-boosting":
                return _evaluate_boosting(engine, args.out, args.artifacts)
            return _predict(engine, args)
        except MetricsOutOfDate:
            print_error(
                "Las métricas están desactualizadas: ejecuta "
                "python -m src.pipelines.transformation.cli metrics y repite."
            )
        except StaleFeatures:
            print_error(
                "Las features están desactualizadas: ejecuta "
                "python -m src.pipelines.features.cli build y repite."
            )
        except (FeatureLeak, SchemaViolation) as error:
            print_error(f"Features rechazadas: {error}")
        except PredictionError as error:
            print_error(str(error))
        except NotEnoughData as error:
            print_error(f"No se puede evaluar: {error}.")
        return EXIT_FAILED

    return run_with_engine(settings, action)


if __name__ == "__main__":
    sys.exit(main())
