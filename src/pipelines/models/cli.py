"""Model commands: composition root."""

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from time import perf_counter
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import Engine

from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.db.prediction_store import PostgresPredictionStore
from src.adapters.db.season_openings import PostgresOpeningLedger
from src.adapters.db.upcoming_store import (
    PostgresUpcomingSource,
    PostgresUpcomingStore,
)
from src.adapters.tracking.mlflow_runs import MlflowRunStore
from src.analytics.cohort import COHORT
from src.application.model_registry import RegistryError, promote, rollback
from src.application.ports import (
    PHASE,
    TARGET,
    ModelMetric,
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
from src.pipelines.manifest import git_state, head_is_pushed, library_versions
from src.pipelines.models.artifacts import NUMERIC_LIBRARIES, model_source_sha256
from src.pipelines.models.data import load_data, load_opened_data
from src.pipelines.models.predict import (
    Predicted,
    PredictionError,
    predict_champion,
    predict_fixture,
    version_warnings,
)
from src.pipelines.models.publish import publish_evaluation
from src.pipelines.models.registry import check_version, register_evaluation
from src.pipelines.models.tracking import (
    TrackingError,
    remember_run,
    track_evaluation,
    tracked_runs,
)
from src.pipelines.models.upcoming import run as run_upcoming
from src.pipelines.models.upcoming_report import describe_upcoming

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
        description="Modelos previos al partido.",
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
    final = commands.add_parser(
        "final",
        help="Evalúa los modelos congelados en la temporada sellada; sin "
        "--open-season sólo ensaya.",
    )
    final.add_argument("--open-season", help="Temporada a abrir; queda registrada.")
    final.add_argument("--reason", help="Por qué se abre.")
    final.add_argument(
        "--repeat-reason",
        help="Por qué se abre otra vez: otra configuración o datos corregidos.",
    )
    final.add_argument(
        "--version",
        action="append",
        default=[],
        help="Resuelve una ambigüedad de M5 y M6; se puede repetir.",
    )
    track = commands.add_parser(
        "track", help="Registra una evaluación en el MLflow local."
    )
    publish = commands.add_parser(
        "publish",
        help="Publica en la base las predicciones de la evaluación final; sin "
        "--write sólo comprueba.",
    )
    publish.add_argument("--write", action="store_true", help="Escribe en la base.")
    publish.add_argument(
        "--out",
        type=Path,
        default=ROOT / "reports" / "s06-final",
        help="Carpeta del manifest de la evaluación final.",
    )
    publish.add_argument("--artifacts", type=Path, default=ROOT / "artifacts" / "final")
    upcoming = commands.add_parser(
        "upcoming",
        help="Predice los partidos de los próximos 7 días; sin --write sólo muestra.",
    )
    upcoming.add_argument("--write", action="store_true", help="Guarda en la base.")
    for command in (track, register):
        command.add_argument(
            "--mlflow", type=Path, default=ROOT / "artifacts" / "mlflow"
        )
    for command in (predict, register, promote_, back, final, publish):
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
        (final, "final"),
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


def _final(engine: Engine, args: argparse.Namespace) -> int:
    # Imported here so that predict does not need matplotlib.
    from src.pipelines.models.final import prepare, rehearsal, run_final

    if args.open_season is None:
        if args.reason is not None or args.repeat_reason is not None:
            raise RegistryError("--reason y --repeat-reason exigen --open-season.")
    elif not (args.reason or "").strip():
        raise RegistryError("Para abrir la temporada indica el motivo (--reason).")
    elif args.open_season not in COHORT.sealed_seasons:
        raise RegistryError(f"Sólo se puede abrir: {', '.join(COHORT.sealed_seasons)}.")
    schema = load_schema()
    registry = PostgresModelRegistry(engine)
    ledger = PostgresOpeningLedger(engine)
    (season,) = COHORT.sealed_seasons
    # Read first: without migration 0011 this fails before the slow checks.
    history = ledger.history(season)
    print("Comprobando la configuración congelada...")
    frozen = prepare(
        registry,
        load_data(engine, schema),
        schema,
        args.registry,
        git=git_state(),
        pushed=head_is_pushed(),
        chosen=args.version,
    )
    if args.open_season is None:
        print(rehearsal(frozen, history))
        return EXIT_OK
    found = run_final(
        frozen,
        ledger,
        registry,
        lambda opening: load_opened_data(engine, schema, opening),
        args.out,
        args.artifacts,
        season=args.open_season,
        reason=args.reason,
        repeat_reason=args.repeat_reason,
        on_opened=lambda opening: print(
            f"Apertura {opening.opening_id} registrada: desde aquí la temporada "
            "cuenta como abierta, termine o no la corrida.",
            flush=True,
        ),
    )
    content = found.manifest["content"]
    print(
        f"Evaluación final en {args.out}. Partidos: {content['n']['test']}. "
        f"Aperturas registradas: {found.openings}. "
        f"Hash del contenido: {found.manifest['content_sha256']}."
    )
    if found.kept_metrics:
        print(
            "Las métricas de test guardadas son distintas y se conservan: "
            f"{', '.join(found.kept_metrics)}."
        )
    if found.retirement:
        print(
            "El campeón no mejora a M0: según la regla se retira. Este comando no "
            f"lo cambia; ejecuta:\n{found.retirement}"
        )
    elif frozen.champion.family != "m0":
        print("El campeón mejora a M0: se mantiene.")
    return EXIT_OK


def _publish(engine: Engine, args: argparse.Namespace) -> int:
    found = publish_evaluation(
        PostgresModelRegistry(engine),
        PostgresOpeningLedger(engine),
        PostgresPredictionStore(engine),
        args.out,
        args.artifacts,
        args.registry,
        write=args.write,
    )
    for version_id, rows in sorted(found.rows.items()):
        print(f"  {version_id}: {rows} predicciones.")
    total = sum(found.rows.values())
    stored = f"{total - found.new} ya estaban"
    if args.write:
        print(f"Publicadas: {found.new} nuevas; {stored}.")
    else:
        print(f"Ensayo, no se escribió: {found.new} nuevas; {stored}. Añade --write.")
    return EXIT_OK


def _upcoming(engine: Engine, args: argparse.Namespace, settings: Settings) -> int:
    git = git_state()
    revision = git["commit"]
    if revision and git["dirty"]:
        revision += "-dirty"
    found, refused = run_upcoming(
        PostgresUpcomingSource(engine),
        PostgresUpcomingStore(engine),
        write=args.write,
        code_revision=revision,
    )
    print(
        describe_upcoming(
            found,
            refused,
            write=args.write,
            zone=ZoneInfo(settings.app_timezone),
            source_sha256=model_source_sha256(),
        )
    )
    return EXIT_OK


def _runs_to_link(folder: Path) -> dict[str, str]:
    """A damaged index costs the MLflow links, never the registration."""
    try:
        return tracked_runs(folder)
    except TrackingError:
        print_error(
            "AVISO: no se puede leer runs.json: se registra sin enlazar las corridas "
            "de MLflow. Para enlazarlas, bórralo y repite track y register."
        )
        return {}


def _register(engine: Engine, args: argparse.Namespace) -> int:
    found = register_evaluation(
        PostgresModelRegistry(engine),
        args.out,
        args.artifacts,
        args.registry,
        model=args.model,
        runs=_runs_to_link(args.mlflow),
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


def _loss(loss: ModelMetric | None) -> str:
    if loss is None or loss.value is None:
        return "s/d"
    score = f"{loss.value:.4f}"
    if loss.low is not None:
        score += f" [{loss.low:.4f}; {loss.high:.4f}]"
    return f"{score} n={loss.n}"


def _list(engine: Engine) -> int:
    registry = PostgresModelRegistry(engine)
    versions = registry.versions()
    if not versions:
        print("No hay versiones registradas.")
        return EXIT_OK
    losses = {
        split: registry.metrics("all", "log_loss", split)
        for split in ("validation", "test")
    }
    print(
        "Versiones (LogLoss [IC 95 %], todas las ligas; validación y, si existe, "
        "test):"
    )
    for found in versions:
        score = _loss(losses["validation"].get(found.version_id))
        if test := losses["test"].get(found.version_id):
            score += f"  test {_loss(test)}"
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
            if args.command == "final":
                return _final(engine, args)
            if args.command == "publish":
                return _publish(engine, args)
            if args.command == "upcoming":
                return _upcoming(engine, args, settings)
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
