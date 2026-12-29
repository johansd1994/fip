"""Bronze to silver command: composition root."""

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sqlalchemy import Engine

from src.adapters.db.gold_store import refresh_team_match_metrics
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.api_football import PROVIDER_NAME
from src.adapters.providers.api_football_details import (
    DETAIL_PARSERS,
    ApiFootballInjuryParser,
)
from src.adapters.providers.api_football_fixtures import (
    ApiFootballDateFixtureParser,
    ApiFootballFixtureParser,
)
from src.application.ports import RowParserPort, SilverStorePort
from src.application.transform import TransformPayloads
from src.config.settings import Settings, get_settings
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)


@dataclass(frozen=True)
class _Step:
    help: str
    label: str
    store: Callable[[Engine], SilverStorePort]
    parsers: tuple[RowParserPort, ...]
    created: str
    added: str


# In dependency order: injuries and details need the fixtures.
def _steps() -> dict[str, _Step]:
    return {
        "fixtures": _Step(
            "Publica en silver los calendarios.",
            "Calendarios",
            PostgresSilverStore,
            (ApiFootballFixtureParser(), ApiFootballDateFixtureParser()),
            "Partidos creados",
            "Revisiones agregadas",
        ),
        "injuries": _Step(
            "Publica las lesiones (y antes los calendarios pendientes).",
            "Lesiones",
            PostgresSnapshotStore,
            (ApiFootballInjuryParser(),),
            "Jugadores creados",
            "Filas agregadas",
        ),
        "details": _Step(
            "Publica el detalle por partido (y antes los calendarios pendientes).",
            "Detalle",
            PostgresSnapshotStore,
            DETAIL_PARSERS,
            "Jugadores creados",
            "Filas agregadas",
        ),
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.transformation.cli",
        description="Normalización de datos almacenados.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, step in _steps().items():
        commands.add_parser(name, help=step.help)
    commands.add_parser("metrics", help="Calcula las métricas gold desde silver.")
    commands.add_parser("all", help="Ejecuta las cuatro en orden.")
    return parser


def _run(engine: Engine, name: str, step: _Step) -> int:
    use_case = TransformPayloads(
        PostgresRawPayloadStore(engine), step.store(engine), step.parsers
    )
    report = use_case.execute(PROVIDER_NAME, f"transform {name}")
    print(
        f"{step.label}: Payloads procesados: {report.payloads}. "
        f"{step.created}: {report.created}. "
        f"{step.added}: {report.added}. "
        f"En cuarentena: {report.quarantined}. "
        f"Revisiones de mapeo: {report.mapping_reviews}. "
        f"Advertencias: {report.warnings}."
    )
    if report.quarantined:
        print_error("Hay filas en cuarentena: revisa bronze.quarantine.")
        return EXIT_FAILED
    return EXIT_OK


def _run_metrics(engine: Engine) -> int:
    report = refresh_team_match_metrics(engine)
    print(
        f"Métricas: Filas creadas: {report.inserted}. "
        f"Actualizadas: {report.updated}. Eliminadas: {report.deleted}."
    )
    return EXIT_OK


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = settings or get_settings()
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG
    steps = _steps()
    # Rows of a fixture that is not in silver yet would end in quarantine.
    chosen = [n for n in steps if n == "fixtures" or args.command in (n, "all")]
    if args.command == "metrics":
        chosen = []

    def action(engine: Engine) -> int:
        codes = [_run(engine, name, steps[name]) for name in chosen]
        if args.command in ("metrics", "all"):
            codes.append(_run_metrics(engine))
        return max(codes)

    return run_with_engine(settings, action)


if __name__ == "__main__":
    sys.exit(main())
