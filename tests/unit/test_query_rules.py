"""Cursor and freshness rules of the read API. All data is synthetic."""

import base64
import json
from datetime import UTC, datetime, timedelta

import pytest

from src.application.errors import InvalidCursor
from src.application.queries.common import (
    MAX_CURSOR,
    MAX_ID,
    Scope,
    decode_cursor,
    encode_cursor,
    freshness_of,
)

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
FILTERS = {"season": "2023", "team_id": None}


def scope(**changes):
    values = {
        "matches": 3,
        "open_matches": 0,
        "oldest_open_kickoff_at": None,
        "observed_at": NOW - timedelta(days=400),
        "sources": ("api_football",),
    }
    return Scope(**values | changes)


def forged(value):
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    return base64.urlsafe_b64encode(raw).decode()


def test_every_issued_cursor_is_accepted():
    # Long names and names whose characters take four bytes.
    for name in ("a" * 300, "\U00020000" * 300, '"\\' * 150):
        cursor = encode_cursor("teams", FILTERS, (name, MAX_ID))
        assert decode_cursor(cursor, "teams", FILTERS) == (name, MAX_ID)


def test_cursor_round_trip():
    cursor = encode_cursor("fixtures", FILTERS, ("é|'; --", 7))
    assert decode_cursor(cursor, "fixtures", dict(FILTERS)) == ("é|'; --", 7)
    assert "2023" not in cursor


@pytest.mark.parametrize(
    "cursor",
    [
        "",
        "not base64 !!",
        "ñ",
        forged(b"\xff\xfe"),
        forged(b"not json"),
        forged([1, 2]),
        forged({"k": ["a", 1]}),
        "A" * (MAX_CURSOR + 4),
        forged(b"[" * 1_500),
    ],
)
def test_malformed_cursor(cursor):
    with pytest.raises(InvalidCursor):
        decode_cursor(cursor, "fixtures", FILTERS)


@pytest.mark.parametrize(
    "key",
    [
        ["a"],
        ["a", "1"],
        ["a", True],
        ["a", 0],
        ["a", MAX_ID + 1],
        [1, 1],
        ["a\x00", 1],
        ["\ud800", 1],
        "ab",
    ],
)
def test_forged_keys_are_rejected(key):
    cursor = encode_cursor("fixtures", FILTERS, ("a", 1))
    content = json.loads(base64.urlsafe_b64decode(cursor))
    with pytest.raises(InvalidCursor):
        decode_cursor(forged(content | {"k": key}), "fixtures", FILTERS)


@pytest.mark.parametrize(
    ("kind", "filters"),
    [("teams", FILTERS), ("fixtures", {"season": "2024", "team_id": None})],
)
def test_cursor_is_bound_to_route_and_filters(kind, filters):
    cursor = encode_cursor("fixtures", FILTERS, ("a", 1))
    with pytest.raises(InvalidCursor):
        decode_cursor(cursor, kind, filters)


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({}, "closed"),
        ({"matches": 0, "observed_at": None}, "unknown"),
        (
            {"open_matches": 1, "oldest_open_kickoff_at": NOW + timedelta(days=1)},
            "fresh",
        ),
        (
            {"open_matches": 1, "oldest_open_kickoff_at": NOW - timedelta(hours=24)},
            "fresh",
        ),
        (
            {"open_matches": 1, "oldest_open_kickoff_at": NOW - timedelta(hours=25)},
            "stale",
        ),
        ({"outdated_metrics": 1}, "stale"),
    ],
)
def test_freshness(changes, status):
    found = scope(**changes)
    result = freshness_of(found, NOW)
    assert (result.status, result.observed_at) == (status, found.observed_at)
