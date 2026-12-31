"""Download, verify and unpack dataset files. Nothing unverified is kept."""

import hashlib
import io
import json
import lzma
import os
import re
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

import httpx

_HOSTS = frozenset(
    {
        "api.github.com",
        "github.com",
        "raw.githubusercontent.com",
        "release-assets.githubusercontent.com",
        "objects.githubusercontent.com",
    }
)
_MAX_REDIRECTS = 5
_CHUNK = 1 << 20
# Nothing about the user or the machine; GitHub requires one.
_HEADERS = {"accept-encoding": "identity", "user-agent": "fip-datasets"}
# GitHub's answer with the 40 characters of the commit and nothing else: the
# usual one also carries all its changes, megabytes for a large commit.
_ONLY_COMMIT = {"accept": "application/vnd.github.sha"}
_MAX_ANSWER = 1 << 10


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


def _redirected(current: httpx.URL, response: httpx.Response) -> httpx.URL:
    try:
        return current.join(response.headers["location"])
    except (KeyError, httpx.InvalidURL):
        raise DatasetError("redirección inválida") from None


@contextmanager
def _answer(
    url: str,
    transport: httpx.BaseTransport | None,
    extra: dict[str, str] | None = None,
) -> Iterator[httpx.Response]:
    """The 200 answer of an allowed host, following redirects between them."""
    # trust_env off: no netrc credentials or proxy settings are picked up.
    with httpx.Client(timeout=60, trust_env=False, transport=transport) as client:
        current = httpx.URL(url)
        for _ in range(_MAX_REDIRECTS + 1):
            if current.scheme != "https" or current.host not in _HOSTS:
                raise DatasetError("dirección no permitida")
            try:
                with client.stream(
                    "GET", current, headers=_HEADERS | (extra or {})
                ) as response:
                    if response.is_redirect:
                        current = _redirected(current, response)
                        continue
                    if response.status_code != 200:
                        raise DatasetError(f"HTTP {response.status_code}")
                    yield response
                    return
            except httpx.HTTPError:  # includes an unusable Location
                raise DatasetError("falló la descarga") from None
        raise DatasetError("demasiadas redirecciones")


def download(
    url: str,
    target: Path,
    sha256: str | None,
    max_bytes: int,
    *,
    transport: httpx.BaseTransport | None = None,
) -> str:
    """Returns the SHA-256 of what was kept; None accepts any content."""
    with _answer(url, transport) as response, _atomic(target) as stream:
        found = _capped(stream, response.iter_bytes(), max_bytes)
        if sha256 is not None and found != sha256:
            raise DatasetError("el SHA-256 no coincide")
    return found


def latest_commit(url: str, *, transport: httpx.BaseTransport | None = None) -> str:
    body = io.BytesIO()
    with _answer(url, transport, _ONLY_COMMIT) as response:
        _capped(body, response.iter_bytes(), _MAX_ANSWER)
    commit = body.getvalue().decode("ascii", "replace").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise DatasetError("la respuesta no trae un commit válido")
    return commit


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


def manifest_entries(directory: Path) -> list[dict[str, str]]:
    path = directory / "manifest.json"
    if not path.is_file():
        return []
    try:
        files = json.loads(path.read_text("utf-8"))["files"]
        if isinstance(files, list) and all(isinstance(f["name"], str) for f in files):
            return files
    except (ValueError, KeyError, TypeError):
        pass
    raise DatasetError("manifest.json no se puede leer")


def is_recorded(directory: Path, name: str) -> bool:
    return any(entry["name"] == name for entry in manifest_entries(directory))


def record_manifest(
    directory: Path, source: str, version: str, name: str, sha256: str
) -> None:
    files = manifest_entries(directory)
    entry = {
        "name": name,
        "source": source,
        "version": version,
        "sha256": sha256,
        "downloaded_at": datetime.now(UTC).isoformat(),
    }
    files = [f for f in files if f["name"] != name] + [entry]
    with _atomic(directory / "manifest.json") as stream:
        stream.write(json.dumps({"files": files}, indent=2).encode())
