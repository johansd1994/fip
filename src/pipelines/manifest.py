"""What makes a generated directory identifiable: hashes, code and a manifest."""

import hashlib
import json
import platform
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

from src.config.settings import ROOT

_NAME = "manifest.json"


def sha256(data: str | bytes) -> str:
    data = data.encode() if isinstance(data, str) else data
    return hashlib.sha256(data).hexdigest()


def _git(*arguments: str) -> str | None:
    """The output of a local git command, or None when it fails."""
    try:
        return subprocess.run(
            ["git", *arguments],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def git_state() -> dict[str, Any]:
    status = _git("status", "--porcelain")
    return {
        "commit": _git("rev-parse", "HEAD"),
        "dirty": None if status is None else bool(status),
    }


def head_is_pushed() -> bool:
    """HEAD is in its upstream tracking ref, as of the last fetch or push."""
    if _git("rev-parse", "--abbrev-ref", "@{upstream}") is None:
        return False
    return _git("merge-base", "--is-ancestor", "HEAD", "@{upstream}") is not None


def library_versions(names: Sequence[str]) -> dict[str, str]:
    return {
        "python": platform.python_version(),
        **{name: version(name) for name in names},
    }


def clear_manifest(out: Path) -> None:
    """Call before writing outputs: without a manifest a run is incomplete."""
    (out / _NAME).unlink(missing_ok=True)


def write_manifest(out: Path, content: dict[str, Any]) -> dict[str, Any]:
    manifest = {
        "content": content,
        "content_sha256": sha256(json.dumps(content, sort_keys=True)),
        "generated_at": datetime.now(UTC).isoformat(),
    }
    (out / _NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest
