"""Download, verify and unpack pinned files. Nothing unverified is kept."""

import hashlib
import json
import lzma
import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

import httpx

_HOSTS = frozenset(
    {
        "github.com",
        "raw.githubusercontent.com",
        "release-assets.githubusercontent.com",
        "objects.githubusercontent.com",
    }
)
_MAX_REDIRECTS = 5
_CHUNK = 1 << 20


class DatasetError(Exception):
    """The message names files and causes, never file content."""


@contextmanager
def _atomic(target: Path) -> Iterator[BinaryIO]:
    """A temporary file that becomes target only if the block succeeds."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    try:
        with partial.open("wb") as stream:
            yield stream
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)


def _capped(stream: BinaryIO, chunks: Iterable[bytes], limit: int) -> str:
    """Writes the chunks and returns their SHA-256."""
    digest = hashlib.sha256()
    size = 0
    for chunk in chunks:
        size += len(chunk)
        if size > limit:
            raise DatasetError("supera el tamaño máximo")
        digest.update(chunk)
        stream.write(chunk)
    return digest.hexdigest()


def download(
    url: str,
    target: Path,
    sha256: str,
    max_bytes: int,
    *,
    transport: httpx.BaseTransport | None = None,
) -> None:
    # trust_env off: no netrc credentials or proxy settings are picked up.
    with httpx.Client(timeout=60, trust_env=False, transport=transport) as client:
        current = httpx.URL(url)
        for _ in range(_MAX_REDIRECTS + 1):
            if current.scheme != "https" or current.host not in _HOSTS:
                raise DatasetError("dirección no permitida")
            try:
                with client.stream(
                    "GET", current, headers={"accept-encoding": "identity"}
                ) as response:
                    if response.is_redirect:
                        current = current.join(response.headers["location"])
                        continue
                    if response.status_code != 200:
                        raise DatasetError(f"HTTP {response.status_code}")
                    with _atomic(target) as stream:
                        found = _capped(stream, response.iter_bytes(), max_bytes)
                        if found != sha256:
                            raise DatasetError("el SHA-256 no coincide")
                    return
            except httpx.HTTPError:
                raise DatasetError("falló la descarga") from None
        raise DatasetError("demasiadas redirecciones")


def is_intact(path: Path, sha256: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == sha256


def decompress(source: Path, target: Path, max_bytes: int) -> None:
    def chunks() -> Iterator[bytes]:
        with lzma.open(source) as packed:
            while chunk := packed.read(_CHUNK):
                yield chunk

    try:
        with _atomic(target) as stream:
            _capped(stream, chunks(), max_bytes)
    except (lzma.LZMAError, EOFError):
        raise DatasetError(f"{source.name} no es un archivo xz completo") from None


def record_manifest(
    directory: Path, source: str, version: str, name: str, sha256: str
) -> None:
    path = directory / "manifest.json"
    files = json.loads(path.read_text("utf-8"))["files"] if path.is_file() else []
    entry = {
        "name": name,
        "source": source,
        "version": version,
        "sha256": sha256,
        "downloaded_at": datetime.now(UTC).isoformat(),
    }
    files = [f for f in files if f["name"] != name] + [entry]
    with _atomic(path) as stream:
        stream.write(json.dumps({"files": files}, indent=2).encode())
