"""Bronze to silver command: composition root."""

import argparse
import sys
from collections.abc import Sequence

from sqlalchemy import Engine

from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.api_football import FIXTURES_ENDPOINT, PROVIDER_NAME
from src.adapters.providers.api_football_fixtures import ApiFootballFixtureParser
from src.application.transform_fixtures import TransformFixtures
from src.config.settings import Settings, get_settings
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.transformation.cli",
        description="Normalización de datos almacenados.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fixtures", help="Publica en silver los calendarios.")
    return parser


def _fixtures(engine: Engine) -> int:
    use_case = TransformFixtures(
        PostgresRawPayloadStore(engine),
        PostgresSilverStore(engine),
        ApiFootballFixtureParser(),
    )
    report = use_case.execute(PROVIDER_NAME, FIXTURES_ENDPOINT, "transform fixtures")
    print(
        f"Payloads procesados: {report.payloads}. "
        f"Partidos creados: {report.fixtures_created}. "
        f"Revisiones agregadas: {report.revisions_added}. "
        f"En cuarentena: {report.quarantined}. "
        f"Revisiones de mapeo: {report.mapping_reviews}. "
        f"Advertencias: {report.warnings}."
    )
    if report.quarantined:
        print_error("Hay filas en cuarentena: revisa bronze.quarantine.")
        return EXIT_FAILED
    return EXIT_OK


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    _parser().parse_args(argv)
    try:
        settings = settings or get_settings()
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG
    return run_with_engine(settings, _fixtures)


if __name__ == "__main__":
    sys.exit(main())
