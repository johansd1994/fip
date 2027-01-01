"""Live worker command: composition root."""

import argparse
import logging
import math
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

import httpx
from pydantic import SecretStr
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InterfaceError, OperationalError

from src.adapters.db.live_predictions import PostgresLivePredictions
from src.adapters.db.live_schedule import PostgresLiveSchedule
from src.adapters.db.live_store import PostgresLiveStore
from src.adapters.db.quota_ledger import PostgresQuotaLedger
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.db.worker_lock import PostgresWorkerLock
from src.adapters.providers.api_football import (
    API_HOST,
    DATE_ENDPOINT,
    PROVIDER_NAME,
    ApiFootballClient,
    ApiFootballLiveFeed,
)
from src.adapters.providers.api_football_fixtures import ApiFootballDateFixtureParser
from src.adapters.providers.api_football_live import parse_live
from src.adapters.providers.synthetic_replay import (
    PROVIDER_NAME as REPLAY_PROVIDER,
)
from src.adapters.providers.synthetic_replay import replay_transport
from src.application.jobs import neutral_code
from src.application.live_predictions import PredictLive
from src.application.live_worker import LiveWorker, StopReason
from src.application.model_registry import RegistryError
from src.application.ports import LEDGER_ACCOUNT
from src.application.transform import TransformPayloads
from src.config.settings import Settings, get_settings
from src.domain.quota import QuotaPolicy
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.live.cli",
        description="Seguimiento de los partidos en curso.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run", help="Consulta el proveedor hasta Ctrl+C.")
    replay = commands.add_parser(
        "replay", help="Repite una jornada sintética en una base de pruebas."
    )
    replay.add_argument(
        "--speed",
        type=float,
        default=60.0,
        help="Segundos simulados por segundo real (60 por defecto).",
    )
    return parser


def _publisher(
    engine: Engine, raw: PostgresRawPayloadStore, provider: str
) -> Callable[[], None]:
    silver = PostgresSilverStore(engine)
    parser = ApiFootballDateFixtureParser()

    def publish() -> None:
        # A run is recorded only when there is something to publish.
        if silver.pending_payload_ids(provider, DATE_ENDPOINT, parser.version):
            TransformPayloads(raw, silver, [parser]).execute(provider, "live transform")

    return publish


def _predictor(engine: Engine, provider: str) -> Callable[[], int | None] | None:
    """In-play predictions with the versioned model; the follow-up needs none."""
    # Imported here: they need the model dependencies, which the follow-up does not.
    try:
        from src.pipelines.in_play.cli import load_model
        from src.pipelines.in_play.fit import params_of
    except ImportError:
        print_error("Sin predicciones en vivo: instala con uv sync --group models.")
        return None
    try:
        model = load_model()
    except RegistryError as error:
        print_error(f"Sin predicciones en vivo. {error}")
        return None
    store = PostgresLivePredictions(engine, provider)
    return PredictLive(store, model["version"], params_of(model)).execute


def _work(
    engine: Engine,
    settings: Settings,
    provider: str,
    api_key: SecretStr,
    transport: httpx.BaseTransport | None,
    clock: Callable[[], datetime],
    sleep: Callable[[float], None],
    until: datetime | None,
) -> int:
    lock = PostgresWorkerLock(engine)
    if not lock.acquire():
        print_error("Ya hay un worker en vivo en esta base: éste no se inicia.")
        return EXIT_FAILED
    policy = QuotaPolicy(
        settings.api_football_daily_budget,
        settings.api_football_per_minute_budget,
        settings.api_football_live_reserve,
    )
    ledger = PostgresQuotaLedger(engine, policy, provider, LEDGER_ACCOUNT, clock)
    client = ApiFootballClient(
        base_url=f"https://{API_HOST}",
        api_key=api_key,
        enabled=True,
        ledger=ledger,
        # The next poll is the retry: none is spent inside one turn.
        max_retries=0,
        transport=transport,
        sleep=sleep,
        clock=clock,
    )
    raw = PostgresRawPayloadStore(engine, clock)
    worker = LiveWorker(
        feed=ApiFootballLiveFeed(client, provider),
        raw=raw,
        live=PostgresLiveStore(engine),
        schedule=PostgresLiveSchedule(engine, provider),
        lock=lock,
        publish_calendar=_publisher(engine, raw, provider),
        predict=_predictor(engine, provider),
        parse_live=parse_live,
        usage=ledger.usage,
        policy=policy,
        clock=clock,
        sleep=sleep,
        # A lost or refused connection may come back. A missing table, a
        # constraint or bad data would only spend requests: they stop it.
        transient=(OperationalError, InterfaceError),
    )
    try:
        reason = worker.run(until)
    except Exception as error:
        print_error(f"El worker se detuvo: {neutral_code(error)}.")
        return EXIT_FAILED
    finally:
        client.close()
        lock.release()
    if reason is StopReason.LOCK_LOST:
        print_error("Se perdió el bloqueo del worker: se detiene sin escribir más.")
        return EXIT_FAILED
    print("Worker detenido.")
    return EXIT_OK


def _replay_start(engine: Engine, now: datetime) -> datetime:
    """Noon of a day after anything replayed before: nothing is mixed."""
    with engine.connect() as connection:
        latest = connection.execute(
            text(
                "SELECT max(attempted_at) FROM metadata.quota_ledger "
                "WHERE provider = :provider"
            ),
            {"provider": REPLAY_PROVIDER},
        ).scalar()
    day = now.date()
    if latest is not None:
        day = max(day, latest.date() + timedelta(days=2))
    return datetime(day.year, day.month, day.day, 12, tzinfo=UTC)


def _replay(
    engine: Engine,
    settings: Settings,
    speed: float,
    clock: Callable[[], datetime] | None,
    sleep: Callable[[float], None] | None,
    until: datetime | None,
) -> int:
    # The configured name was checked; this is what the server really opened.
    with engine.connect() as connection:
        name = connection.execute(text("SELECT current_database()")).scalar_one()
    if not name.endswith("_test"):
        return _refused()
    start = _replay_start(engine, _utc_now())
    if clock is None or sleep is None:
        began = time.monotonic()

        def clock() -> datetime:
            return start + timedelta(seconds=(time.monotonic() - began) * speed)

        def sleep(seconds: float) -> None:
            time.sleep(seconds / speed)

    else:
        start = clock()
    print(f"Datos sintéticos (proveedor {REPLAY_PROVIDER}) en la base {name}.")
    return _work(
        engine,
        settings,
        REPLAY_PROVIDER,
        SecretStr("synthetic"),
        replay_transport(start, clock),
        clock,
        sleep,
        until or start + timedelta(hours=5),
    )


def _refused() -> int:
    print_error(
        "La repetición sólo se ejecuta contra una base cuyo nombre termine en _test."
    )
    return EXIT_CONFIG


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    transport: httpx.BaseTransport | None = None,
    clock: Callable[[], datetime] | None = None,
    sleep: Callable[[float], None] | None = None,
    until: datetime | None = None,
) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = settings or get_settings()
        database = make_url(settings.database_url).database
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("src.application.live_worker").setLevel(logging.INFO)

    if args.command == "replay":
        if not (database or "").endswith("_test"):
            return _refused()
        if not (math.isfinite(args.speed) and args.speed > 0):
            print_error("--speed debe ser un número finito y mayor que cero.")
            return EXIT_CONFIG
        return run_with_engine(
            settings,
            lambda engine: _replay(engine, settings, args.speed, clock, sleep, until),
        )

    if not settings.live_enabled:
        print_error("El seguimiento en vivo está apagado: define LIVE_ENABLED=true.")
        return EXIT_CONFIG
    if not settings.api_football_enabled:
        print_error(
            "API-Football está deshabilitada: define API_FOOTBALL_ENABLED=true."
        )
        return EXIT_CONFIG
    if not settings.api_football_key.get_secret_value().strip():
        print_error("Falta la clave: define API_FOOTBALL_KEY.")
        return EXIT_CONFIG
    return run_with_engine(
        settings,
        lambda engine: _work(
            engine,
            settings,
            PROVIDER_NAME,
            settings.api_football_key,
            transport,
            clock or _utc_now,
            sleep or time.sleep,
            until,
        ),
    )


if __name__ == "__main__":
    sys.exit(main())
