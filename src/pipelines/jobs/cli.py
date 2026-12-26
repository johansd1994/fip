"""Job worker command: composition root."""

import argparse
import sys
import time
from collections.abc import Sequence

from sqlalchemy import Engine
from sqlalchemy.exc import InterfaceError, OperationalError

from src.adapters.db.job_store import PostgresJobStore
from src.application.jobs import MAX_ATTEMPTS, JobState, Outcome, RunNextJob
from src.config.settings import Settings, get_settings
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)
from src.pipelines.jobs.handlers import job_handlers

POLL_SECONDS = 2.0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.jobs.cli",
        description="Worker de los trabajos locales encolados por la API.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    work = commands.add_parser("work", help="Ejecuta trabajos hasta Ctrl+C.")
    work.add_argument(
        "--drain",
        action="store_true",
        help="Sale cuando no queda ninguno pendiente ni en curso.",
    )
    return parser


def _line(outcome: Outcome) -> str:
    head = f"Trabajo {outcome.job_id} ({outcome.type.value}), "
    head += f"intento {outcome.attempts} de {MAX_ATTEMPTS}: "
    if outcome.state is None:
        return head + "se perdió el bloqueo y no se registró el resultado."
    if outcome.state is JobState.SUCCEEDED:
        return head + "terminado."
    tail = "se reintentará" if outcome.state is JobState.QUEUED else "sin más intentos"
    return head + f"falló ({outcome.error_code}), {tail}."


def _work(engine: Engine, drain: bool) -> int:
    store = PostgresJobStore(engine)
    runner = RunNextJob(store, job_handlers(engine))
    finished = failed = 0
    waiting = False
    # A wrong address or password fails here; a cut further on is retried.
    engine.connect().close()
    while True:
        try:
            outcome = runner.execute()
        except (OperationalError, InterfaceError):
            if drain:
                raise
            print_error("Base de datos no disponible; se reintentará.")
            time.sleep(POLL_SECONDS)
            continue
        if outcome is None:
            if drain:
                if not store.unfinished():
                    break
                if not waiting:
                    print("Esperando un trabajo que tiene otro worker.", flush=True)
                    waiting = True
            time.sleep(POLL_SECONDS)
            continue
        print(_line(outcome), flush=True)
        finished += outcome.state is JobState.SUCCEEDED
        failed += outcome.state is JobState.FAILED
        # Outside a drain, a passing problem gets time before the next attempt.
        if outcome.state is JobState.QUEUED and not drain:
            time.sleep(POLL_SECONDS)
    print(f"Cola vacía. Terminados: {finished}. Fallidos: {failed}.")
    return EXIT_FAILED if failed else EXIT_OK


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = settings or get_settings()
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG
    return run_with_engine(settings, lambda engine: _work(engine, args.drain))


if __name__ == "__main__":
    sys.exit(main())
