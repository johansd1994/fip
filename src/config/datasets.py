"""Load the pinned season datasets from configs/datasets.yaml."""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from src.config.settings import ROOT

DATASETS_PATH = ROOT / "configs" / "datasets.yaml"
EXTERNAL_DIR = ROOT / "data" / "external"


class DatasetConfigError(ValueError):
    pass


@dataclass(frozen=True)
class DatasetFile:
    name: str
    sha256: str
    competition: str | None = None  # 11footy code the file controls


@dataclass(frozen=True)
class Dataset:
    name: str
    version: str | None  # release tag or commit; None until pinned
    url_template: str
    files: tuple[DatasetFile, ...]  # match data
    players: DatasetFile | None = None

    @property
    def downloads(self) -> tuple[DatasetFile, ...]:
        extra = () if self.players is None else (self.players,)
        return (*self.files, *extra)

    def url(self, file: DatasetFile) -> str:
        return self.url_template.format(version=self.version, name=file.name)

    def directory(self, root: Path) -> Path:
        return root / self.name / str(self.version)


@dataclass(frozen=True)
class DailyDataset:
    """A source read at its latest commit: nothing to pin."""

    url_template: str
    latest_url: str
    season: int
    folders: dict[str, int]  # folder of the source to API-Football league id
    players_template: str | None = None
    # Reviewed: by league id, a team spelling to the one the results are linked by.
    aliases: dict[int, dict[str, str]] = field(default_factory=dict)

    def url(self, commit: str, folder: str) -> str:
        return self.url_template.format(commit=commit, folder=folder)

    def files(self, commit: str) -> dict[str, str]:
        """Name of each file of a commit to its URL."""
        found = {f"{f}.csv": self.url(commit, f) for f in self.folders}
        if self.players_template is not None:
            found |= {
                f"{f}_players.csv": self.players_template.format(
                    commit=commit, folder=f
                )
                for f in self.folders
            }
        return found


@dataclass(frozen=True)
class Datasets:
    eleven_footy: Dataset
    openfootball: Dataset
    leagues: dict[str, int]  # 11footy code to API-Football league id
    teams: dict[str, int]  # reviewed: 11footy team id to API-Football team id
    open_matchday: DailyDataset | None = None


def _dataset(document: dict[str, Any], name: str) -> Dataset:
    entry = document[name]
    version = entry["version"]
    files = tuple(
        DatasetFile(file, values["sha256"], values.get("competition"))
        for file, values in entry["files"].items()
    )
    players = entry.get("players")
    if players is not None:
        players = DatasetFile(players["name"], players["sha256"])
    version = None if version is None else str(version)
    return Dataset(name, version, entry["url"], files, players)


def _daily(entry: dict[str, Any]) -> DailyDataset:
    folders = {str(name): int(league) for name, league in entry["folders"].items()}
    # They name local files and parts of a URL.
    if not all(re.fullmatch(r"[A-Za-z0-9_-]+", name) for name in folders):
        raise ValueError("folder name")
    return DailyDataset(
        entry["url"],
        entry["latest"],
        int(entry["season"]),
        folders,
        entry.get("players"),
        {
            int(league): {str(k): str(v) for k, v in names.items()}
            for league, names in entry.get("aliases", {}).items()
        },
    )


def load_datasets(path: Path = DATASETS_PATH) -> Datasets:
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        return Datasets(
            _dataset(document, "eleven_footy"),
            _dataset(document, "openfootball"),
            {str(code): int(league) for code, league in document["leagues"].items()},
            {str(k): int(v) for k, v in document.get("teams", {}).items()},
            (
                _daily(document["open_matchday"])
                if "open_matchday" in document
                else None
            ),
        )
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError, AttributeError):
        raise DatasetConfigError("configs/datasets.yaml cannot be read") from None
