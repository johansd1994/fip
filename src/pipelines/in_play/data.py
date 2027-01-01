"""Match timelines of the pinned 11footy league files, one process per file."""

import tempfile
from collections.abc import Collection
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from src.adapters.providers.dataset_files import DatasetError, decompress, is_intact
from src.adapters.providers.eleven_footy_events import Timelines, read_timelines
from src.config.datasets import EXTERNAL_DIR, Dataset, DatasetFile

_MAX_UNPACKED = 1024 * 1024 * 1024


def _read(file: DatasetFile, directory: Path, seasons: Collection[int]) -> Timelines:
    source = directory / file.name
    if not is_intact(source, file.sha256):
        raise DatasetError(
            f"{file.name} falta o está alterado; ejecuta "
            "uv run python -m src.pipelines.datasets.cli download"
        )
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch) / file.name.removesuffix(".xz")
        decompress(source, target, _MAX_UNPACKED)
        return read_timelines(target, seasons)


def load_timelines(
    dataset: Dataset, seasons: Collection[int], root: Path = EXTERNAL_DIR
) -> tuple[Timelines, dict[str, str]]:
    """The five leagues together, and the SHA-256 of each file read."""
    files = [f for f in dataset.files if not f.name.startswith("european-cups")]
    read = partial(_read, directory=dataset.directory(root), seasons=tuple(seasons))
    with ProcessPoolExecutor(max_workers=len(files)) as pool:
        parts = list(pool.map(read, files))
    found = Timelines()
    for part in parts:
        found.matches += part.matches
        found.discarded |= part.discarded
        found.ignored += part.ignored
    found.matches.sort(key=lambda m: m.match_id)
    return found, {f.name: f.sha256 for f in files}
