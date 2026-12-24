"""Model commands: composition root."""

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
from sqlalchemy import Engine

from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.tracking.mlflow_runs import MlflowRunStore
from src.application.model_registry import RegistryError, promote, rollback
from src.application.ports import (
    PHASE,
    TARGET,
    ModelState,
    ModelVersion,
    PromotionKind,
)
from src.config.settings import ROOT, Settings, get_settings
from src.domain.feature_schema import SchemaViolation
from src.domain.features import FeatureLeak
from src.ml.baselines.score_matrix import score_matrix
from src.ml.boosting.models import BOOSTING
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
    predict_champion,
    predict_fixture,
    version_warnings,
)
from src.pipelines.models.registry import check_version, register_evaluation
from src.pipelines.models.tracking import (
    TrackingError,
    remember_run,
    track_evaluation,
    tracked_runs,
)

TOP_SCORES = 5
LAST_CHANGES = 10
_KINDS = {
    PromotionKind.PROMOTION: "promoción",
    PromotionKind.ROLLBACK: "vuelta atrás",
}
SERVED = (*ORDER, *BOOSTING)
_STATES = {
    ModelState.CANDIDATE: "candidato",
    ModelState.CHAMPION: "campeón",
    ModelState.RETIRED: "retirado",
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.models.cli",
        description="Modelos previos al partido (temporadas abiertas).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    evaluate = commands.add_parser("evaluate", help="Ajusta, compara y reporta.")
    predict = commands.add_parser("predict", help="Probabilidades de un partido.")
    predict.add_argument("--fixture-id", type=int, required=True)
    predict.add_argument(
        "--model",
        choices=SERVED,
        help="Usa una carpeta de evaluación en vez del campeón.",
    )
    for option in ("--out", "--artifacts"):
        predict.add_argument(option, type=Path, help="Carpeta de una evaluación.")
    register = commands.add_parser(
        "register", help="Registra los modelos de una evaluación."
    )
    register.add_argument("--model", choices=SERVED, help="Sólo ese modelo.")
    promote_ = commands.add_parser("promote", help="Hace campeón a una versión.")
    promote_.add_argument("--version", required=True)
    promote_.add_argument(
        "--against-rule",
        action="store_true",
        help="Aunque la regla de decisión no lo haya elegido.",
    )
    back = commands.add_parser("rollback", help="Vuelve al campeón anterior.")
    for command in (promote_, back):
        command.add_argument("--reason", required=True)
    commands.add_parser("list", help="Versiones, campeón y promociones.")
    track = commands.add_parser(
        "track", help="Registra una evaluación en el MLflow local."
    )
    for command in (track, register):
        command.add_argument(
            "--mlflow", type=Path, default=ROOT / "artifacts" / "mlflow"
        )
    for command in (predict, register, promote_, back):
        command.add_argument(
            "--registry", type=Path, default=ROOT / "artifacts" / "registry"
        )
    boosting = commands.add_parser(
        "evaluate-boosting", help="Compara M5 y M6 con M1, con ablación."
    )
    for command, folder in (
        (evaluate, "models"),
        (register, "models"),
        (track, "models"),
        (boosting, "boosting"),
    ):
        command.add_argument(
            "--out", type=Path, default=ROOT / "reports" / "generated" / folder
        )
        if command is not track:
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
    used = content["libraries"]
    extra = [name for name in ("xgboost", "lightgbm") if name in used]
    changed = version_warnings(
        content,
        git_state(),
        library_versions((*NUMERIC_LIBRARIES, *extra)) if used else {},
        model_source_sha256(),
    )
    if found.champion:
        label = "Campeón sin servir" if found.notice else "Versión"
        lines.insert(1, f"{label}: {found.champion}.")
    if found.notice:
        lines.insert(0, found.notice)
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
    data = load_data(engine, schema)
    if args.model or args.out or args.artifacts:
        found = predict_fixture(
            data,
            args.out or ROOT / "reports" / "generated" / "models",
            args.artifacts or ROOT / "artifacts" / "models",
            schema,
            args.fixture_id,
            args.model,
        )
    else:
        registry = PostgresModelRegistry(engine)
        found = predict_champion(data, registry, schema, args.registry, args.fixture_id)
    print(_describe(found))
    return EXIT_OK


def _register(engine: Engine, args: argparse.Namespace) -> int:
    found = register_evaluation(
        PostgresModelRegistry(engine),
        args.out,
        args.artifacts,
        args.registry,
        model=args.model,
        runs=tracked_runs(args.mlflow),
    )
    for version_id, new in found:
        print(f"{version_id}: {'registrada' if new else 'ya estaba registrada'}.")
    print(f"Versiones: {len(found)}, {sum(new for _, new in found)} nuevas.")
    return EXIT_OK


def _track(args: argparse.Namespace) -> int:
    """No database: the evaluation folder is everything it reads."""
    try:
        evaluation, run_id, new = track_evaluation(
            MlflowRunStore(args.mlflow), args.out
        )
        remember_run(args.mlflow, evaluation, run_id)
    except (PredictionError, TrackingError) as error:
        print_error(str(error))
        return EXIT_FAILED
    except Exception as error:  # exception text can hold paths or settings
        print_error(f"No se pudo registrar en MLflow: {type(error).__name__}.")
        return EXIT_FAILED
    state = "registrada" if new else "ya estaba registrada"
    print(f"Evaluación {state} en MLflow: corrida {run_id}.")
    return EXIT_OK


def _change_champion(engine: Engine, args: argparse.Namespace) -> int:
    registry = PostgresModelRegistry(engine)

    def check(version: ModelVersion) -> None:
        schema = load_schema()
        check_version(version, load_data(engine, schema), schema, args.registry)

    if args.command == "promote":
        change = promote(
            registry,
            args.version,
            args.reason,
            against_rule=args.against_rule,
            check=check,
        )
    else:
        change = rollback(registry, args.reason, check=check)
    against = " Queda registrado: contra la regla." if change.against_rule else ""
    print(
        f"Campeón: {change.version_id} (antes: "
        f"{change.previous_version_id or 'ninguno'}).{against}"
    )
    return EXIT_OK


def _list(engine: Engine) -> int:
    registry = PostgresModelRegistry(engine)
    versions = registry.versions()
    if not versions:
        print("No hay versiones registradas.")
        return EXIT_OK
    losses = registry.metrics("all", "log_loss")
    print("Versiones (LogLoss de validación [IC 95 %], todas las ligas):")
    for found in versions:
        loss = losses.get(found.version_id)
        score = "s/d"
        if loss and loss.value is not None:
            score = f"{loss.value:.4f}"
            if loss.low is not None:
                score += f" [{loss.low:.4f}; {loss.high:.4f}]"
            score += f" n={loss.n}"
        chosen = ", elegido por la regla" if found.chosen_by_rule else ""
        print(f"  {found.version_id}  {_STATES[found.state]}  {score}{chosen}")
    changes = registry.history(TARGET, PHASE)[-LAST_CHANGES:]
    print("Últimas promociones:" if changes else "Sin promociones: no hay campeón.")
    for change in changes:
        when = change.promoted_at.isoformat() if change.promoted_at else "-"
        against = " [contra la regla]" if change.against_rule else ""
        print(
            f"  {when}  {_KINDS[change.kind]}  "
            f"{change.previous_version_id or 'ninguno'} -> {change.version_id}  "
            f"{change.reason}{against}"
        )
    return EXIT_OK


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "track":
        return _track(args)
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
            if args.command == "register":
                return _register(engine, args)
            if args.command in ("promote", "rollback"):
                return _change_champion(engine, args)
            if args.command == "list":
                return _list(engine)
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
        except (PredictionError, RegistryError, TrackingError) as error:
            print_error(str(error))
        except NotEnoughData as error:
            print_error(f"No se puede evaluar: {error}.")
        return EXIT_FAILED

    return run_with_engine(settings, action)


if __name__ == "__main__":
    sys.exit(main())
