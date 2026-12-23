"""Load the collection scope from configs/policies.yaml."""

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from src.config.settings import ROOT

POLICIES_PATH = ROOT / "configs" / "policies.yaml"


class PolicyError(ValueError):
    pass


@dataclass(frozen=True)
class CollectionScope:
    competitions: tuple[str, ...]
    seasons: tuple[int, ...]


def _unique_list(scope: dict[str, Any], key: str, item_type: type) -> list[Any]:
    values = scope.get(key)
    if (
        not isinstance(values, list)
        or not values
        # An exact type check: bool is a subclass of int.
        or any(type(value) is not item_type for value in values)
        or len(set(values)) != len(values)
    ):
        raise PolicyError(f"scope.{key} must be a non-empty list without duplicates")
    return values


def load_policies(path: Path, known_competitions: Collection[str]) -> CollectionScope:
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError):
        raise PolicyError("The policies file cannot be read") from None
    scope = document.get("scope") if isinstance(document, dict) else None
    if not isinstance(scope, dict):
        raise PolicyError("The policies file has no scope section")
    competitions = _unique_list(scope, "league_allowlist", str)
    if any(slug not in known_competitions for slug in competitions):
        raise PolicyError("scope.league_allowlist has an unknown competition")
    seasons = _unique_list(scope, "season_allowlist", int)
    return CollectionScope(tuple(competitions), tuple(seasons))
