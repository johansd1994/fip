"""Season datasets command: composition root for download and import."""

import argparse
import io
import sys
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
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
from src.adapters.db.result_import import ResultReport, Results, import_results
from src.adapters.db.sheet_import import (
    SEASONS,
    FootyData,
    MatchdayData,
    SheetReport,
    import_sheets,
    unlink_player,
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
    latest_commit,
    manifest_entries,
    record_manifest,
)
from src.adapters.providers.eleven_footy import (
    read_matches,
    read_players,
    read_sheet_details,
    read_sheets,
)
from src.adapters.providers.open_matchday import read_appearances, read_results
from src.adapters.providers.openfootball import denied_results, read_control
from src.config.datasets import (
    DATASETS_PATH,
    EXTERNAL_DIR,
    DailyDataset,
    Dataset,
    DatasetConfigError,
    DatasetFile,
    Datasets,
    load_datasets,
)
from src.config.settings import Settings, get_settings
from src.domain.providers import OPEN_MATCHDAY
from src.pipelines.cli_support import (
    CONFIG_ERROR,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    print_error,
    run_with_engine,
)
from src.pipelines.datasets.player_links import (
    SAMPLE_DIR,
    FootySources,
    report_links,
    stored_links,
)

# Far above the pinned files: they only stop a runaway answer.
_MAX_DOWNLOAD = 200 * 1024 * 1024
_MAX_UNPACKED = 1024 * 1024 * 1024
_UNPINNED = "Falta fijar la versión de {} en configs/datasets.yaml."


def _at_least_one(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("debe ser 1 o más")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipelines.datasets.cli",
        description="Conjuntos de datos de temporadas.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("download", help="Descarga y verifica los archivos fijados.")
    load = commands.add_parser("import", help="Simula la importación.")
    load.add_argument("--apply", action="store_true", help="Escribe en la base.")
    commands.add_parser("refresh", help="Descarga los últimos resultados diarios.")
    results = commands.add_parser("import-results", help="Simula su importación.")
    results.add_argument("--apply", action="store_true", help="Escribe en la base.")
    links = commands.add_parser(
        "link-players", help="Informa los vínculos de jugadores; no escribe."
    )
    links.add_argument(
        "--sample", type=_at_least_one, default=100, help="Uniones a revisar."
    )
    links.add_argument("--seed", type=int, default=1)
    links.add_argument("--output", type=Path, help="Archivo de la muestra.")
    sheets = commands.add_parser(
        "import-players", help="Simula la importación de jugadores y planillas."
    )
    sheets.add_argument("--apply", action="store_true", help="Escribe en la base.")
    unlink = commands.add_parser(
        "unlink-player", help="Simula deshacer el vínculo de un jugador."
    )
    unlink.add_argument("--player-id", type=_at_least_one, required=True)
    unlink.add_argument("--apply", action="store_true", help="Escribe en la base.")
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
        for file in dataset.downloads:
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


_DAILY = "open_matchday"


def _refresh(
    source: DailyDataset, root: Path, transport: httpx.BaseTransport | None
) -> int:
    """All the files of the latest commit. None is recorded unless all arrive, and
    only a recorded download is ever imported."""
    try:
        commit = latest_commit(source.latest_url, transport=transport)
        directory = root / _DAILY / commit
        recorded = {e["name"]: e["sha256"] for e in manifest_entries(directory)}
        arrived: dict[str, str] = {}
        for name, url in source.files(commit).items():
            expected = recorded.get(name)
            if expected is not None and is_intact(directory / name, expected):
                continue
            try:
                arrived[name] = download(
                    url,
                    directory / name,
                    expected,
                    _MAX_DOWNLOAD,
                    transport=transport,
                )
            except DatasetError as error:
                raise DatasetError(f"{name}: {error}") from None
        for name, sha256 in arrived.items():
            if name not in recorded:  # a file fetched again keeps its time
                record_manifest(directory, _DAILY, commit, name, sha256)
    except (DatasetError, OSError) as error:
        cause = error if isinstance(error, DatasetError) else type(error).__name__
        print_error(f"No se actualizó: {cause}.")
        return EXIT_FAILED
    if arrived:
        print(f"Descargado el commit {commit}: {len(arrived)} archivos.")
    else:
        print(f"El commit {commit} ya estaba descargado y verificado.")
    return EXIT_OK


class _NoDownload(DatasetError):
    """Nothing complete was downloaded; altered files are another error."""


def _newest(
    source: DailyDataset, root: Path, suffix: str
) -> tuple[dict[int, Path], str, datetime]:
    """The verified files of the complete download made last, by league id, with
    its commit and time."""
    wanted = {f"{folder}{suffix}" for folder in source.folders}
    found = []
    for directory in (root / _DAILY).glob("*"):
        entries = {e["name"]: e for e in manifest_entries(directory)}
        if wanted <= set(entries):
            at = max(
                datetime.fromisoformat(entries[n]["downloaded_at"]) for n in wanted
            )
            found.append((at, directory, entries))
    if not found:
        raise _NoDownload(
            "no hay una descarga completa; ejecuta "
            "uv run python -m src.pipelines.datasets.cli refresh"
        )
    observed_at, directory, entries = max(found, key=lambda f: f[0])
    paths = {}
    for folder, league in source.folders.items():
        name = f"{folder}{suffix}"
        if not is_intact(directory / name, entries[name]["sha256"]):
            raise DatasetError(
                f"{name} falta o está alterado; ejecuta "
                "uv run python -m src.pipelines.datasets.cli refresh"
            )
        paths[league] = directory / name
    return paths, directory.name, observed_at


def _newest_download(source: DailyDataset, root: Path) -> tuple[Results, str, datetime]:
    paths, commit, observed_at = _newest(source, root, ".csv")
    results = {league: read_results(path) for league, path in paths.items()}
    return results, commit, observed_at


def _print_results(report: ResultReport, apply: bool) -> None:
    def listed(values: dict[str, int]) -> str:
        return ", ".join(f"{k}: {n}" for k, n in values.items() if n) or "ninguno"

    if not apply:
        print("Simulación: no se escribió nada. Usa --apply para importar.")
    new = {c.name: c.new for c in report.competitions}
    print(f"Nombres vinculados: {report.links}.")
    print(f"Resultados nuevos: {listed(new)}.")
    print(f"Ya iguales: {report.equal}. Repetidas: {report.repeated}.")
    print(f"Correcciones propias: {report.corrected}.")
    print(f"Discrepancias: {report.discrepancies}.")
    print(f"En cuarentena: {listed(report.quarantined)}.")
    print(f"Eliminatorias sin publicar: {report.unpublished}.")
    print(f"Nombres sin vincular: {', '.join(report.unlinked) or 'ninguno'}.")
    for c in report.competitions:
        print(
            f"{c.name}: último resultado {c.last_result or 'ninguno'}; "
            f"pendientes anteriores a la descarga: {c.pending}."
        )


def _import_results(engine: Engine, datasets: Datasets, root: Path, apply: bool) -> int:
    source = datasets.open_matchday
    assert source is not None
    try:
        results, commit, observed_at = _newest_download(source, root)
        calendars = (ApiFootballFixtureParser(), ApiFootballDateFixtureParser())
        report = import_results(
            engine,
            results,
            source.season,
            commit,
            observed_at,
            calendars=calendars,
            apply=apply,
        )
    except DatasetError as error:
        print_error(f"No se importó: {error}.")
        return EXIT_FAILED
    _print_results(report, apply)
    return EXIT_OK


def _verify(dataset: Dataset, files: Sequence[DatasetFile], root: Path) -> None:
    if dataset.version is None:
        raise DatasetError(_UNPINNED.format(dataset.name).rstrip("."))
    for file in files:
        if not is_intact(dataset.directory(root) / file.name, file.sha256):
            raise DatasetError(
                f"{file.name} falta o está alterado; ejecuta "
                "uv run python -m src.pipelines.datasets.cli download"
            )


def _verified(datasets: Datasets, root: Path) -> None:
    for dataset in (datasets.eleven_footy, datasets.openfootball):
        _verify(dataset, dataset.files, root)


@contextmanager
def _unpacked(dataset: Dataset, file: DatasetFile, root: Path) -> Iterator[Path]:
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch) / file.name.removesuffix(".xz")
        decompress(dataset.directory(root) / file.name, target, _MAX_UNPACKED)
        yield target


def _read(datasets: Datasets, root: Path) -> tuple[Matches, set[str], int]:
    """11footy matches, those the control denies and those it cannot check."""
    matches: dict = {}
    footy = datasets.eleven_footy
    for file in footy.files:
        with _unpacked(footy, file, root) as path:
            matches |= read_matches(path)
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


def _sources(datasets: Datasets, root: Path, seasons: set[str]) -> FootySources:
    footy = datasets.eleven_footy
    if footy.players is None:
        raise DatasetError("falta players en configs/datasets.yaml")
    _verify(footy, footy.downloads, root)
    matches: dict = {}
    sheets = []
    for file in footy.files:
        with _unpacked(footy, file, root) as path:
            matches |= read_matches(path)
            sheets += read_sheets(path, seasons)
    with _unpacked(footy, footy.players, root) as path:
        names, merges = read_players(path, {s.player_id for s in sheets})
    return FootySources(matches, sheets, names, merges)


def _link_players(
    engine: Engine, datasets: Datasets, root: Path, args: argparse.Namespace
) -> int:
    output = args.output or SAMPLE_DIR / f"player-links-seed{args.seed}.md"
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.open("a", encoding="utf-8").close()  # before a minute of work
    except OSError:
        print_error(f"No se emparejó: no se puede escribir en {output}.")
        return EXIT_FAILED
    try:
        report_links(
            engine,
            lambda seasons: _sources(datasets, root, seasons),
            datasets.leagues,
            args.sample,
            args.seed,
            output,
        )
    except DatasetError as error:
        print_error(f"No se emparejó: {error}.")
        return EXIT_FAILED
    return EXIT_OK


def _footy_data(datasets: Datasets, root: Path) -> tuple[FootyData, FootySources]:
    """What is imported, and what the link rule reads (earlier seasons too)."""
    footy = datasets.eleven_footy
    if footy.players is None:
        raise DatasetError("falta players en configs/datasets.yaml")
    _verify(footy, footy.downloads, root)
    matches: dict = {}
    sheets = []
    details: dict = {}
    for file in footy.files:
        with _unpacked(footy, file, root) as path:
            found = read_matches(path)
            matches |= found
            sheets += read_sheets(path, {str(season) for _, season in found})
            details |= read_sheet_details(path, SEASONS)
    with _unpacked(footy, footy.players, root) as path:
        wanted = {s.player_id for s in sheets}
        wanted |= {p["player_id"] for rows in details.values() for p in rows}
        names, merges = read_players(path, wanted)
    full = {player_id: name for player_id, (name, _) in names.items()}
    return (
        FootyData(matches, details, full, merges, str(footy.version)),
        FootySources(matches, sheets, names, merges),
    )


def _matchday_data(datasets: Datasets, root: Path) -> MatchdayData | None:
    source = datasets.open_matchday
    if source is None or source.players_template is None:
        return None
    try:
        paths, commit, _ = _newest(source, root, "_players.csv")
    except _NoDownload as missing:
        print(f"Open Matchday no se importa: {missing}.")
        return None
    appearances = {league: read_appearances(path) for league, path in paths.items()}
    return MatchdayData(appearances, source.season, commit, source.aliases)


def _print_sheets(report: SheetReport, apply: bool) -> None:
    if not apply:
        print("Simulación: no se escribió nada. Usa --apply para importar.")
    for (competition, season, provider), tally in report.tallies.items():
        rules = ", ".join(f"{k}: {n}" for k, n in sorted(tally.quarantined.items()))
        notes = ["Open Matchday"] if provider == OPEN_MATCHDAY else []
        if notes or tally.covered:
            notes.append(f"{tally.covered} de otra fuente")
        other = f" ({'; '.join(notes)})" if notes else ""
        print(
            f"{competition} {season}{other}: {tally.matches} partidos con "
            f"planilla; jugadores vinculados {len(tally.linked)}, nuevos "
            f"{len(tally.new)}, dudosos {len(tally.doubtful)}; filas de "
            f"estadística {tally.statistics}; goles que no cuadran: "
            f"{tally.goal_mismatches}; cuarentena: {rules or 'ninguna'}."
        )
    print(f"Partidos vinculados: {report.matches_linked}.")
    if report.unlinked:
        print(f"Nombres de equipo sin vincular: {', '.join(report.unlinked)}.")


def _import_players(engine: Engine, datasets: Datasets, root: Path, apply: bool) -> int:
    try:
        footy, sources = _footy_data(datasets, root)
        report = import_sheets(
            engine,
            footy,
            _matchday_data(datasets, root),
            datasets.leagues,
            datasets.teams,
            lambda connection: stored_links(connection, sources, datasets.leagues),
            datetime.now(UTC),
            apply=apply,
        )
    except DatasetError as error:
        print_error(f"No se importó: {error}.")
        return EXIT_FAILED
    _print_sheets(report, apply)
    return EXIT_OK


def _unlink(engine: Engine, player_id: int, apply: bool) -> int:
    new, moved = unlink_player(engine, player_id, apply=apply)
    if not moved:
        print(f"El jugador {player_id} no tiene vínculos que deshacer.")
    elif apply:
        print(f"Separados {moved} identificadores en el jugador nuevo {new}.")
    else:
        print(f"Simulación: se separarían {moved} identificadores. Usa --apply.")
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
        daily = args.command in ("refresh", "import-results")
        if daily and datasets.open_matchday is None:
            raise DatasetConfigError("no daily source")
        if args.command not in ("download", "refresh"):
            settings = settings or get_settings()
    except DatasetConfigError:
        print_error("No se puede leer configs/datasets.yaml.")
        return EXIT_CONFIG
    except Exception:  # validation errors can echo configured values
        print_error(CONFIG_ERROR)
        return EXIT_CONFIG
    if args.command == "download":
        return _download(datasets, external, transport)
    if args.command == "refresh":
        assert datasets.open_matchday is not None
        return _refresh(datasets.open_matchday, external, transport)
    assert settings is not None
    if args.command == "link-players":
        return run_with_engine(
            settings,
            lambda engine: _link_players(engine, datasets, external, args),
        )
    if args.command == "unlink-player":
        return run_with_engine(
            settings, lambda engine: _unlink(engine, args.player_id, args.apply)
        )
    action = {
        "import": _import,
        "import-results": _import_results,
        "import-players": _import_players,
    }[args.command]
    return run_with_engine(
        settings, lambda engine: action(engine, datasets, external, args.apply)
    )


if __name__ == "__main__":
    sys.exit(main())
