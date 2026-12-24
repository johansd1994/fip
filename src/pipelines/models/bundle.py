"""The files of one registered version: parameters, samples and their manifest."""

import json
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.application.ports import ModelVersion
from src.pipelines.manifest import clear_manifest, sha256, write_manifest

_MANIFEST = "manifest.json"
SAMPLES = "samples.json"


class ArtifactError(Exception):
    """A registered file is missing or does not match its hash."""


@dataclass(frozen=True)
class Bundle:
    content: dict[str, Any]  # of its manifest
    folder: Path

    def read(self, name: str) -> bytes:
        """One file of the bundle, only if it is the registered one."""
        try:
            data = (self.folder / name).read_bytes()
        except OSError as error:
            raise ArtifactError(name) from error
        if sha256(data) != self.content["files"].get(name):
            raise ArtifactError(name)
        return data

    def json(self, name: str) -> Any:
        return json.loads(self.read(name))

    def verify(self) -> None:
        for name in self.content["files"]:
            self.read(name)


def content_sha256(content: Mapping[str, Any]) -> str:
    return sha256(json.dumps(content, sort_keys=True))


def open_bundle(root: Path, version: ModelVersion) -> Bundle:
    """The manifest must be the registered one; files are checked when read."""
    folder = root / version.artifact_path
    try:
        content = json.loads((folder / _MANIFEST).read_text("utf-8"))["content"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ArtifactError(_MANIFEST) from error
    if content_sha256(content) != version.artifact_sha256:
        raise ArtifactError(_MANIFEST)
    return Bundle(content, folder)


def is_intact(root: Path, version: ModelVersion) -> bool:
    try:
        open_bundle(root, version).verify()
    except ArtifactError:
        return False
    return True


def write_bundle(folder: Path, content: dict, files: Mapping[str, bytes]) -> None:
    """The manifest goes last: without it the folder serves nothing."""
    folder.mkdir(parents=True, exist_ok=True)
    clear_manifest(folder)
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    write_manifest(folder, content)


def discard(folder: Path) -> None:
    shutil.rmtree(folder, ignore_errors=True)
