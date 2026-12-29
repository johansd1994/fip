"""Season datasets command: composition root for download and import."""

import argparse
import io
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlalchemy import Engine

from src.adapters.db.dataset_import import (
    ImportReport,
    Matches,
    import_matches,
    refuse_pending_calendars,
)
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.api_football_fixtures import (
    ApiFootballDateFixtureParser,
    ApiFootballFixtureParser,
)
from src.adapters.providers.dataset_files import (
    DatasetError,
    decompress,
    download,
    is_intact,
    is_recorded,
    record_manifest,
)
from src.adapters.providers.eleven_footy import read_matches
from src.adapters.providers.openfootball import denied_results, read_control
from src.config.datasets import (
    DATASETS_PATH,
    EXTERNAL_DIR,
    Dataset,
    DatasetConfigError,
    DatasetFile,
    Datasets,
    load_datasets,
)
from src.config.settings import Settings, get_settings
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)

# Far above the pinned files: they only stop a runaway answer.
_MAX_DOWNLOAD = 200 * 1024 * 1024
_MAX_UNPACKED = 1024 * 1024 * 1024
_UNPINNED = "Falta fijar la versión de {} en configs/datasets.yaml."


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.datasets.cli",
        description="Conjuntos de datos de temporadas.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("download", help="Descarga y verifica los archivos fijados.")
    load = commands.add_parser("import", help="Simula la importación.")
    load.add_argument("--apply", action="store_true", help="Escribe en la base.")
    return parser


def _download(
    datasets: Datasets, root: Path, transport: httpx.BaseTransport | None
) -> int:
    code = EXIT_OK
    for dataset in (datasets.eleven_footy, datasets.openfootball):
        if dataset.version is None:
            print_error(_UNPINNED.format(dataset.name))
            code = EXIT_CONFIG
            continue
        for file in dataset.files:
            try:
                _fetch(dataset, file, root, transport)
                continue
            except DatasetError as error:
                print_error(f"{file.name}: {error}.")
            except OSError as error:  # its text can hold local paths
                cause = type(error).__name__
                print_error(f"{file.name}: no se pudo descargar ({cause}).")
            code = code or EXIT_FAILED
    return code


def _fetch(
    dataset: Dataset,
    file: DatasetFile,
    root: Path,
    transport: httpx.BaseTransport | None,
) -> None:
    directory = dataset.directory(root)
    target = directory / file.name
    version = str(dataset.version)
    if is_intact(target, file.sha256):
        # An interrupted run can leave a file without its entry.
        if not is_recorded(directory, file.name):
            record_manifest(directory, dataset.name, version, file.name, file.sha256)
        print(f"{file.name}: ya estaba verificado.")
        return
    download(dataset.url(file), target, file.sha256, _MAX_DOWNLOAD, transport=transport)
    record_manifest(directory, dataset.name, version, file.name, file.sha256)
    print(f"{file.name}: descargado y verificado.")


def _verified(datasets: Datasets, root: Path) -> None:
    for dataset in (datasets.eleven_footy, datasets.openfootball):
        if dataset.version is None:
            raise DatasetError(_UNPINNED.format(dataset.name).rstrip("."))
        for file in dataset.files:
            if not is_intact(dataset.directory(root) / file.name, file.sha256):
                raise DatasetError(
                    f"{file.name} falta o está alterado; ejecuta "
                    "uv run python -m src.pipelines.datasets.cli download"
                )


def _read(datasets: Datasets, root: Path) -> tuple[Matches, set[str], int]:
    """11footy matches, those the control denies and those it cannot check."""
    matches: dict = {}
    footy = datasets.eleven_footy
    with tempfile.TemporaryDirectory() as scratch:
        for file in footy.files:
            unpacked = Path(scratch) / file.name.removesuffix(".xz")
            decompress(footy.directory(root) / file.name, unpacked, _MAX_UNPACKED)
            matches |= read_matches(unpacked)
            unpacked.unlink()
    control = datasets.openfootball
    checks = [
        row
        for file in control.files
        for row in read_control(
            control.directory(root) / file.name, str(file.competition)
        )
    ]
    denied, unchecked = denied_results(matches, checks, "2025")
    return matches, denied, unchecked


def _print(report: ImportReport, unchecked: int, apply: bool) -> None:
    def listed(values: dict[str, int]) -> str:
        return ", ".join(f"{k}: {n}" for k, n in values.items()) or "ninguno"

    if not apply:
        print("Simulación: no se escribió nada. Usa --apply para importar.")
    print(f"Vínculos nuevos: {listed(report.links)}.")
    print(f"Partidos nuevos: {report.fixtures}.")
    print(f"Revisiones: {report.revisions}. Discrepancias: {report.discrepancies}.")
    print(f"Revisiones de mapeo: {report.reviews}. Advertencias: {report.warnings}.")
    print(f"En cuarentena: {listed(report.quarantined)}.")
    print(f"Partidos de 2025/26 sin control: {unchecked}.")
    print(f"Equipos nuevos: {', '.join(report.new_teams) or 'ninguno'}.")
    print(f"Posibles duplicados: {', '.join(report.namesakes) or 'ninguno'}.")
    print(f"Parejas sin aplicar: {', '.join(report.unapplied) or 'ninguna'}.")
    print(f"Equipos sin vincular: {', '.join(report.unlinked_teams) or 'ninguno'}.")


def _import(engine: Engine, datasets: Datasets, root: Path, apply: bool) -> int:
    try:
        _verified(datasets, root)
        calendars = (ApiFootballFixtureParser(), ApiFootballDateFixtureParser())
        # Early, before unpacking; the import checks again under its lock.
        refuse_pending_calendars(PostgresSilverStore(engine), calendars)
        matches, denied, unchecked = _read(datasets, root)
        version = str(datasets.eleven_footy.version)
        report = import_matches(
            engine,
            matches,
            datasets.leagues,
            datasets.teams,
            denied,
            version,
            datetime.now(UTC),
            calendars=calendars,
            apply=apply,
        )
    except DatasetError as error:
        print_error(f"No se importó: {error}.")
        return EXIT_FAILED
    _print(report, unchecked, apply)
    return EXIT_OK


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    config: Path = DATASETS_PATH,
    external: Path = EXTERNAL_DIR,
    transport: httpx.BaseTransport | None = None,
) -> int:
    args = _parser().parse_args(argv)
    # Team names go beyond what a Windows console or a redirection can encode.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    try:
        datasets = load_datasets(config)
        if args.command != "download":
            settings = settings or get_settings()
    except DatasetConfigError:
        print_error("No se puede leer configs/datasets.yaml.")
        return EXIT_CONFIG
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG
    if args.command == "download":
        return _download(datasets, external, transport)
    assert settings is not None
    return run_with_engine(
        settings, lambda engine: _import(engine, datasets, external, args.apply)
    )


if __name__ == "__main__":
    sys.exit(main())
