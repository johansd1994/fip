"""Cursor, freshness and page shared by the read queries."""

import base64
import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from src.application.errors import InvalidCursor
from src.domain.fixtures import FINISHED_STATUSES

MAX_ID = 2**63 - 1
MAX_CURSOR = 2048  # room for any real name, whatever its alphabet
# Statuses after which a match is not expected to change.
CLOSED_STATUSES = FINISHED_STATUSES | {"AWD", "WO", "CANC", "ABD"}
# How long after kickoff an open match means the stored data is behind.
OVERDUE_AFTER = timedelta(hours=24)

Clock = Callable[[], datetime]
Key = tuple[str, int]  # (sort value, id) of the last row of a page


def utc_now() -> datetime:
    return datetime.now(UTC)


class FreshnessStatus(StrEnum):
    CLOSED = "closed"  # every match is final: age does not matter
    FRESH = "fresh"
    STALE = "stale"
    UNKNOWN = "unknown"  # nothing stored for this query


@dataclass(frozen=True)
class Freshness:
    status: FreshnessStatus
    observed_at: datetime | None


@dataclass(frozen=True)
class Scope:
    """The matches behind one answer, whatever the page shows."""

    matches: int
    open_matches: int
    oldest_open_kickoff_at: datetime | None
    observed_at: datetime | None  # latest observation
    sources: tuple[str, ...]
    outdated_metrics: int = 0  # finished matches that gold does not reflect yet


def freshness_of(scope: Scope, now: datetime) -> Freshness:
    oldest = scope.oldest_open_kickoff_at
    if not scope.matches:
        status = FreshnessStatus.UNKNOWN
    elif scope.outdated_metrics or (oldest and oldest < now - OVERDUE_AFTER):
        status = FreshnessStatus.STALE
    elif scope.open_matches:
        status = FreshnessStatus.FRESH
    else:
        status = FreshnessStatus.CLOSED
    return Freshness(status, scope.observed_at)


@dataclass(frozen=True)
class Page[T]:
    items: tuple[T, ...]
    next_cursor: str | None
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


def _fingerprint(kind: str, filters: Mapping[str, object]) -> str:
    canonical = json.dumps([kind, filters], sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def encode_cursor(kind: str, filters: Mapping[str, object], key: Key) -> str:
    content = {"f": _fingerprint(kind, filters), "k": list(key)}
    raw = json.dumps(content, ensure_ascii=False)
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str, kind: str, filters: Mapping[str, object]) -> Key:
    """Nothing in a cursor is trusted: it may have been edited by the caller."""
    if not 0 < len(cursor) <= MAX_CURSOR:
        raise InvalidCursor
    try:
        content = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
        issued, key = content["f"], content["k"]
        value, row_id = key
        value.encode()  # half of a surrogate pair is not valid text
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise InvalidCursor from None
    valid = (
        issued == _fingerprint(kind, filters)
        and isinstance(key, list)
        and isinstance(value, str)
        and "\x00" not in value
        and type(row_id) is int
        and 0 < row_id <= MAX_ID
    )
    if not valid:
        raise InvalidCursor
    return value, row_id


def page[T](
    rows: Sequence[T],
    limit: int,
    key_of: Callable[[T], Key],
    kind: str,
    filters: Mapping[str, object],
    scope: Scope,
    now: datetime,
) -> Page[T]:
    """rows holds one more than the limit when there is a next page."""
    items = tuple(rows[:limit])
    cursor = None
    if len(rows) > limit:
        cursor = encode_cursor(kind, filters, key_of(items[-1]))
    return Page(
        items, cursor, scope.observed_at, scope.sources, freshness_of(scope, now)
    )
