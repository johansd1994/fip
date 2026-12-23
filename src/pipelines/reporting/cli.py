"""Report command: composition root."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import Engine

from src.config.settings import ROOT, Settings, get_settings
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)
from src.pipelines.reporting.report import write_report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.reporting.cli",
        description="Reportes sobre datos almacenados (sólo lectura).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    eda = commands.add_parser("eda", help="Genera el análisis exploratorio.")
    eda.add_argument("--out", type=Path, default=ROOT / "reports" / "generated" / "eda")
    return parser


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = settings or get_settings()
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG

    def action(engine: Engine) -> int:
        manifest = write_report(engine, args.out)
        content = manifest["content"]
        print(
            f"Reporte generado en {args.out}. "
            f"Partidos: {content['counts']['fixtures']}. "
            f"Hash del contenido: {manifest['content_sha256']}."
        )
        if content["quality"]["gold_out_of_date"]:
            print_error(
                "Las métricas están desactualizadas: ejecuta "
                "python -m src.pipelines.transformation.cli metrics y repite."
            )
            return EXIT_FAILED
        return EXIT_OK

    return run_with_engine(settings, action)


if __name__ == "__main__":
    sys.exit(main())
