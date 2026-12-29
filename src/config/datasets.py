"""Load the pinned season datasets from configs/datasets.yaml."""

from dataclasses import dataclass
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
    files: tuple[DatasetFile, ...]

    def url(self, file: DatasetFile) -> str:
        return self.url_template.format(version=self.version, name=file.name)

    def directory(self, root: Path) -> Path:
        return root / self.name / str(self.version)


@dataclass(frozen=True)
class Datasets:
    eleven_footy: Dataset
    openfootball: Dataset
    leagues: dict[str, int]  # 11footy code to API-Football league id
    teams: dict[str, int]  # reviewed: 11footy team id to API-Football team id


def _dataset(document: dict[str, Any], name: str) -> Dataset:
    entry = document[name]
    version = entry["version"]
    files = tuple(
        DatasetFile(file, values["sha256"], values.get("competition"))
        for file, values in entry["files"].items()
    )
    return Dataset(name, None if version is None else str(version), entry["url"], files)


def load_datasets(path: Path = DATASETS_PATH) -> Datasets:
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        return Datasets(
            _dataset(document, "eleven_footy"),
            _dataset(document, "openfootball"),
            {str(code): int(league) for code, league in document["leagues"].items()},
            {str(k): int(v) for k, v in document.get("teams", {}).items()},
        )
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError, AttributeError):
        raise DatasetConfigError("configs/datasets.yaml cannot be read") from None
