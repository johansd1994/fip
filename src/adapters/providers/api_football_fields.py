"""Typed readers over provider rows. Errors name fields, never values."""

from collections.abc import Mapping
from typing import Any, TypeGuard

from src.domain.fixtures import InvalidFixture

_MAX_ID = 2**63 - 1
# Names are indexed; an oversized one would abort the whole payload.
_MAX_TEXT = 200


def is_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def bounded(value: str, path: str) -> str:
    if len(value) > _MAX_TEXT:
        raise InvalidFixture("DQ03", f"{path} is too long")
    return value


def get(source: Mapping[str, Any], path: str) -> Any:
    """A required, non-null value at a dotted path."""
    value: Any = source
    for key in path.split("."):
        if not isinstance(value, dict):
            raise InvalidFixture("DQ03", f"{path} is not inside an object")
        value = value.get(key)
        if value is None:
            raise InvalidFixture("DQ01", f"{path} is missing")
    return value


def positive_id(row: Mapping[str, Any], path: str) -> int:
    value = get(row, path)
    if not is_int(value) or not 0 < value <= _MAX_ID:
        raise InvalidFixture("DQ03", f"{path} is not a positive integer")
    return value


def string(row: Mapping[str, Any], path: str) -> str:
    value = get(row, path)
    if not isinstance(value, str):
        raise InvalidFixture("DQ03", f"{path} is not text")
    if not value.strip():
        raise InvalidFixture("DQ01", f"{path} is empty")
    return bounded(value.strip(), path)


def optional_string(source: Mapping[str, Any], key: str, path: str) -> str | None:
    value = source.get(key)
    if value is not None and not isinstance(value, str):
        raise InvalidFixture("DQ03", f"{path} is not text")
    return bounded((value or "").strip(), path) or None
