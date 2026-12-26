"""Injuries, events and statistics of one match, as stored."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from src.application.errors import InvalidCursor, ResourceNotFound
from src.application.queries.common import (
    CLOSED_STATUSES,
    Clock,
    Freshness,
    Scope,
    decode_cursor,
    encode_cursor,
    freshness_of,
)
from src.application.queries.fixtures import Ref
from src.domain.match_detail import SnapshotKind

_KIND = "events"


class Availability(StrEnum):
    NOT_COLLECTED = "not_collected"  # nothing stored: says nothing about the match
    EMPTY = "empty"  # stored, and it holds nothing for this query
    AVAILABLE = "available"


@dataclass(frozen=True)
class Injury:
    team: Ref
    player: Ref
    report_kind: str
    reason: str


@dataclass(frozen=True)
class Event:
    sequence: int  # position in the provider's list
    team: Ref
    player: Ref | None
    related_player: Ref | None
    related_role: str | None
    type: str
    detail: str
    elapsed: int
    extra: int | None


@dataclass(frozen=True)
class Statistic:
    team: Ref
    code: str
    value: float | None
    unit: str


@dataclass(frozen=True)
class Snapshot:
    content_id: int  # the same while the stored content does not change
    observed_at: datetime
    provider: str


@dataclass(frozen=True)
class FixtureCollected:
    status: str | None  # of the revision; None: none stored by then
    kickoff_at: datetime | None
    snapshot: Snapshot | None  # None: never collected
    rows: tuple[Injury | Event | Statistic, ...]


class MatchDetailQueries(Protocol):
    def fixture_rows(
        self,
        fixture_id: int,
        kind: SnapshotKind,
        as_of: datetime | None,
        after: int | None,
        limit: int | None,
    ) -> FixtureCollected | None:
        """None: unknown fixture. after and limit page events by sequence."""
        ...


@dataclass(frozen=True)
class FixtureCollection:
    fixture_id: int
    availability: Availability
    items: tuple[Injury | Event | Statistic, ...] | None  # None: not collected
    next_cursor: str | None
    as_of: datetime | None  # the instant asked for; freshness has the observation
    source: tuple[str, ...]
    freshness: Freshness


def _scope(found: FixtureCollected) -> Scope:
    snapshot = found.snapshot
    if snapshot is None:
        return Scope(0, 0, None, None, ())
    is_open = found.status is not None and found.status not in CLOSED_STATUSES
    return Scope(
        1,
        int(is_open),
        found.kickoff_at if is_open else None,
        snapshot.observed_at,
        (snapshot.provider,),
    )


class GetFixtureRows:
    def __init__(self, queries: MatchDetailQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(
        self,
        fixture_id: int,
        kind: SnapshotKind,
        as_of: datetime | None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> FixtureCollection:
        """Only events are paged: pass a limit for them."""
        bound = {"fixture": fixture_id, "as_of": as_of}
        walked = after = None
        if cursor is not None:
            walked, position = decode_cursor(cursor, _KIND, bound)
            after = position - 1  # shifted below: a cursor id is never zero
        more = None if limit is None else limit + 1
        found = self._queries.fixture_rows(fixture_id, kind, as_of, after, more)
        if found is None:
            raise ResourceNotFound
        snapshot = found.snapshot
        current = None if snapshot is None else str(snapshot.content_id)
        # A newer picture replaced the list the cursor was walking.
        if walked is not None and walked != current:
            raise InvalidCursor
        rows = found.rows[:limit]
        next_cursor = None
        if current is not None and len(found.rows) > len(rows):
            last = rows[-1]
            assert isinstance(last, Event)  # only events are limited
            next_cursor = encode_cursor(_KIND, bound, (current, last.sequence + 1))
        if snapshot is None:
            availability = Availability.NOT_COLLECTED
        elif rows or walked is not None:
            availability = Availability.AVAILABLE
        else:
            availability = Availability.EMPTY
        scope = _scope(found)
        return FixtureCollection(
            fixture_id,
            availability,
            None if snapshot is None else rows,
            next_cursor,
            as_of,
            scope.sources,
            freshness_of(scope, self._clock()),
        )
