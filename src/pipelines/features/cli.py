"""Feature commands: composition root."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import Engine

from src.config.settings import ROOT, Settings, get_settings
from src.domain.feature_schema import SchemaViolation
from src.domain.features import FEATURE_VERSION, FeatureLeak
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)
from src.pipelines.features.build import build_features_table, load_schema
from src.pipelines.features.dataset import (
    MetricsOutOfDate,
    StaleFeatures,
    write_dataset,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.features.cli",
        description="Features previas al partido (temporadas abiertas).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build", help="Calcula y guarda gold.match_features.")
    dataset = commands.add_parser("dataset", help="Exporta el dataset con etiquetas.")
    dataset.add_argument(
        "--out", type=Path, default=ROOT / "artifacts" / "datasets" / FEATURE_VERSION
    )
    return parser


def _build(engine: Engine) -> int:
    report = build_features_table(engine, load_schema())
    print(f"Features: Partidos: {report.rows}. Snapshots nuevos: {report.written}.")
    return EXIT_OK


def _dataset(engine: Engine, out: Path) -> int:
    manifest = write_dataset(engine, out, load_schema())
    content = manifest["content"]
    print(
        f"Dataset generado en {out}. Filas: {content['rows']}. "
        f"Sin resultado: {content['without_result']}. "
        f"Hash del contenido: {manifest['content_sha256']}."
    )
    return EXIT_OK


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = settings or get_settings()
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG

    def action(engine: Engine) -> int:
        try:
            if args.command == "build":
                return _build(engine)
            return _dataset(engine, args.out)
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
            # Both messages name rules, fixtures and features, never values.
            print_error(f"Features rechazadas: {error}")
        return EXIT_FAILED

    return run_with_engine(settings, action)


if __name__ == "__main__":
    sys.exit(main())
