"""Season ingestion command: composition root."""

import argparse
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError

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
from src.application.ports import RunState
from src.config.policies import POLICIES_PATH, PolicyError, load_policies
from src.config.settings import Settings, get_settings
from src.domain.quota import QuotaPolicy

LEDGER_ACCOUNT = "default"

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_CONFIG = 2
EXIT_STOPPED = 3


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _error(message: str) -> None:
    print(message, file=sys.stderr)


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


def _engine(settings: Settings) -> Engine:
    return create_engine(
        settings.database_url,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )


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
        _error(f"Archivo inválido, omitido: {name}")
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
        _error(f"La ingesta falló: {report.error_code}.")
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
        _error("Configuración inválida: revisa las variables de entorno.")
        return EXIT_CONFIG

    if args.command == "import-local" and not args.dir.is_dir():
        _error("La carpeta indicada no existe.")
        return EXIT_CONFIG
    if args.command == "seasons" and args.execute:
        if not settings.api_football_enabled:
            _error("API-Football está deshabilitada: define API_FOOTBALL_ENABLED=true.")
            return EXIT_CONFIG
        if not settings.api_football_key.get_secret_value().strip():
            _error("Falta la clave: define API_FOOTBALL_KEY.")
            return EXIT_CONFIG

    # Nothing below may print exception text: it can hold the URL or the key.
    try:
        engine = _engine(settings)
        try:
            if args.command == "import-local":
                return _import_local(engine, args.dir)
            return _seasons(
                engine, settings, args.execute, policy_path, transport, sleep
            )
        finally:
            engine.dispose()
    except PolicyError as error:
        _error(f"Configuración inválida en policies.yaml: {error}")
        return EXIT_CONFIG
    except SQLAlchemyError:
        _error(
            "Base de datos no disponible o sin migraciones "
            "(uv run alembic upgrade head)."
        )
        return EXIT_FAILED
    except KeyboardInterrupt:
        _error("Interrumpido.")
        return EXIT_FAILED
    except Exception as error:
        _error(f"Error inesperado: {type(error).__name__}.")
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
