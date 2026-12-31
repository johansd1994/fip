"""Card forecast commands: composition root. Only `upcoming --write` writes."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from time import perf_counter
from zoneinfo import ZoneInfo

from sqlalchemy import Engine

from src.adapters.db.card_store import PostgresCardSource, PostgresCardStore
from src.config.settings import ROOT, Settings, get_settings
from src.pipelines.cards.data import load_matches
from src.pipelines.cards.evaluate import EVALUATION, TUNING, NotEnoughData, evaluate
from src.pipelines.cards.report import write
from src.pipelines.cards.upcoming import run as run_upcoming
from src.pipelines.cards.upcoming_report import describe_cards_run
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)
from src.pipelines.manifest import git_state


def _upcoming(engine: Engine, write_rows: bool, settings: Settings) -> int:
    git = git_state()
    revision = git["commit"]
    if revision and git["dirty"]:
        revision += "-dirty"
    found, refused = run_upcoming(
        PostgresCardSource(engine),
        PostgresCardStore(engine),
        write=write_rows,
        code_revision=revision,
    )
    zone = ZoneInfo(settings.app_timezone)
    print(describe_cards_run(found, refused, write=write_rows, zone=zone))
    return EXIT_OK


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.cards.cli",
        description="Pronóstico de tarjetas amarillas.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("evaluate", help="Ajusta en 2022/23, mide 2023/24.")
    command.add_argument("--out", type=Path, default=ROOT / "artifacts" / "cards")
    command = commands.add_parser("upcoming", help="Tarjetas de los próximos partidos.")
    command.add_argument("--write", action="store_true", help="Guarda en la base.")
    args = parser.parse_args(argv)
    try:
        settings = settings or get_settings()
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG

    def action(engine: Engine) -> int:
        if args.command == "upcoming":
            return _upcoming(engine, args.write, settings)
        start = perf_counter()
        matches = load_matches(engine)
        if {m.season for m in matches} != {TUNING, EVALUATION}:
            print_error("Faltan partidos de 2022/23 o de 2023/24.")
            return EXIT_FAILED
        try:
            report = evaluate(matches)
        except NotEnoughData as missing:
            print_error(f"No hay datos de tarjetas suficientes en {missing}.")
            return EXIT_FAILED
        write(report, args.out)
        found = report["results"]["probable"]
        print(
            f"Evaluación en {args.out}. Aceptado con titulares probables: "
            f"equipo {found['team']['accepted']}, titular "
            f"{found['starters']['accepted']}. Tiempo: {perf_counter() - start:.0f} s."
        )
        return EXIT_OK

    return run_with_engine(settings, action)


if __name__ == "__main__":
    sys.exit(main())
