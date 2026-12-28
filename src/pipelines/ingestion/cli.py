"""Season ingestion command: composition root."""

import argparse
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import Engine

from src.adapters.db.quota_ledger import PostgresQuotaLedger
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.providers.api_football import (
    API_HOST,
    FIXTURES_ENDPOINT,
    LEAGUE_IDS,
    PROVIDER_NAME,
    ApiFootballClient,
    ApiFootballSeasonFixtures,
    season_params,
)
from src.adapters.providers.api_football_files import read_season_files
from src.application.ingest_seasons import (
    IngestSeasons,
    SeasonRequest,
    import_seasons,
    plan_pending,
)
from src.application.ports import LEDGER_ACCOUNT, RunState
from src.config.policies import POLICIES_PATH, PolicyError, load_policies
from src.config.settings import Settings, get_settings
from src.domain.quota import QuotaPolicy
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    EXIT_STOPPED,
    print_error,
    run_with_engine,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.ingestion.cli",
        description="Ingesta de calendarios por temporada.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    seasons = commands.add_parser(
        "seasons", help="Descarga temporadas pendientes (simulación por defecto)."
    )
    seasons.add_argument(
        "--execute", action="store_true", help="Consulta el proveedor y guarda."
    )
    local = commands.add_parser("import-local", help="Importa archivos ya descargados.")
    local.add_argument("--dir", type=Path, required=True, help="Carpeta de archivos.")
    return parser


def _print_pending(pending: Sequence[SeasonRequest]) -> None:
    for request in pending:
        print(f"  {request.competition} {request.season}")


def _import_local(engine: Engine, directory: Path) -> int:
    report = import_seasons(
        PostgresRawPayloadStore(engine),
        PROVIDER_NAME,
        FIXTURES_ENDPOINT,
        read_season_files(directory),
        "import-local",
    )
    print(
        f"Guardados: {report.stored_count}. Sin cambios: {report.duplicate_count}. "
        f"Inválidos: {len(report.invalid)}."
    )
    for name in report.invalid:
        print_error(f"Archivo inválido, omitido: {name}")
    return EXIT_FAILED if report.invalid else EXIT_OK


def _seasons(
    engine: Engine,
    settings: Settings,
    execute: bool,
    policy_path: Path,
    transport: httpx.BaseTransport | None,
    sleep: Callable[[float], None],
) -> int:
    scope = load_policies(policy_path, LEAGUE_IDS)
    store = PostgresRawPayloadStore(engine)
    pending = plan_pending(
        scope.competitions,
        scope.seasons,
        season_params,
        store.stored_params(PROVIDER_NAME, FIXTURES_ENDPOINT),
    )
    if not execute:
        print("Simulación: no se consulta el proveedor ni se escribe nada.")
        _print_pending(pending)
        print(f"Solicitudes que se usarían: {len(pending)}")
        return EXIT_OK

    ledger = PostgresQuotaLedger(
        engine,
        QuotaPolicy(
            settings.api_football_daily_budget,
            settings.api_football_per_minute_budget,
            settings.api_football_live_reserve,
        ),
        PROVIDER_NAME,
        LEDGER_ACCOUNT,
    )
    client = ApiFootballClient(
        base_url=f"https://{API_HOST}",
        api_key=settings.api_football_key,
        enabled=settings.api_football_enabled,
        ledger=ledger,
        transport=transport,
        sleep=sleep,
    )
    try:
        use_case = IngestSeasons(
            store, ApiFootballSeasonFixtures(client), sleep=sleep, clock=_utc_now
        )
        report = use_case.execute(pending, "seasons --execute")
    finally:
        client.close()

    print(
        f"Solicitudes: {report.request_count}. Guardados: {report.stored_count}. "
        f"Pendientes: {len(report.pending)}."
    )
    _print_pending(report.pending)
    if report.rejected:
        print(f"Rechazadas: {len(report.rejected)}.")
        for rejected in report.rejected:
            print(f"  {rejected.competition} {rejected.season}: {rejected.error}")
    if report.state is RunState.STOPPED:
        retry = "sin fecha de reintento"
        if report.retry_at is not None:
            local = report.retry_at.astimezone(ZoneInfo(settings.app_timezone))
            retry = f"reintentar a partir de {local.isoformat(timespec='seconds')}"
        print(f"Detenido por cuota: {retry}.")
        return EXIT_STOPPED
    if report.state is RunState.FAILED:
        print_error(f"La ingesta falló: {report.error_code}.")
        return EXIT_FAILED
    print("Ingesta completada.")
    return EXIT_OK


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    policy_path: Path = POLICIES_PATH,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = settings or get_settings()
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG

    if args.command == "import-local" and not args.dir.is_dir():
        print_error("La carpeta indicada no existe.")
        return EXIT_CONFIG
    if args.command == "seasons" and args.execute:
        if not settings.api_football_enabled:
            print_error(
                "API-Football está deshabilitada: define API_FOOTBALL_ENABLED=true."
            )
            return EXIT_CONFIG
        if not settings.api_football_key.get_secret_value().strip():
            print_error("Falta la clave: define API_FOOTBALL_KEY.")
            return EXIT_CONFIG

    def command(engine: Engine) -> int:
        try:
            if args.command == "import-local":
                return _import_local(engine, args.dir)
            return _seasons(
                engine, settings, args.execute, policy_path, transport, sleep
            )
        except PolicyError as error:
            print_error(f"Configuración inválida en policies.yaml: {error}")
            return EXIT_CONFIG

    return run_with_engine(settings, command)


if __name__ == "__main__":
    sys.exit(main())
