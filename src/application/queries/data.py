"""State of the stored data: ingestion runs and the provider quota."""

import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from typing import Protocol
from uuid import UUID

from src.application.errors import InvalidCursor
from src.application.ports import LEDGER_ACCOUNT
from src.application.queries.common import (
    Clock,
    Freshness,
    Page,
    Scope,
    decode_cursor,
    freshness_of,
    page,
)
from src.domain.quota import QuotaPolicy

_RUNS = "runs"
# A failure code is a class name. Anything else could carry provider text.
_NEUTRAL = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")


@dataclass(frozen=True)
class RunRow:
    run_id: str
    provider: str
    command: str  # a constant of the code, never its arguments
    state: str
    started_at: datetime
    finished_at: datetime | None
    request_count: int
    stored_count: int
    error_code: str | None


@dataclass(frozen=True)
class RunFilters:
    provider: str | None = None
    state: str | None = None


@dataclass(frozen=True)
class QuotaUsage:
    """What the persistent ledger says for one account."""

    attempted_utc_day: int
    attempted_last_24h: int
    attempted_last_minute: int
    blocked_until: datetime | None
    latest_attempt_at: datetime | None
    observed_at: datetime | None  # of the latest answer that reported what is left
    daily_remaining: int | None
    minute_remaining: int | None


class DataQueries(Protocol):
    def list_runs(
        self, filters: RunFilters, after: tuple[datetime, str] | None, limit: int
    ) -> tuple[Sequence[RunRow], Scope]:
        """Latest first, then by id."""
        ...

    def quota_usage(self, provider: str, account: str, now: datetime) -> QuotaUsage: ...


@dataclass(frozen=True)
class ObservedQuota:
    at: datetime
    daily_remaining: int | None
    minute_remaining: int | None


@dataclass(frozen=True)
class Quota:
    provider: str
    utc_day: str
    attempted_utc_day: int
    daily_limit: int
    per_minute_limit: int
    attempted_last_24h: int
    attempted_last_minute: int
    remaining_last_24h: int
    blocked_until: datetime | None
    observed: ObservedQuota | None
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


class ListRuns:
    def __init__(self, queries: DataQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(
        self, filters: RunFilters, cursor: str | None, limit: int
    ) -> Page[RunRow]:
        bound = asdict(filters)
        after = None
        if cursor is not None:
            value = decode_cursor(cursor, _RUNS, bound)[0]
            started, _, run_id = value.partition("|")
            try:
                after = datetime.fromisoformat(started), str(UUID(run_id))
            except ValueError:
                raise InvalidCursor from None
        rows, scope = self._queries.list_runs(filters, after, limit + 1)
        found = page(
            rows,
            limit,
            lambda row: (f"{row.started_at.isoformat()}|{row.run_id}", 1),
            _RUNS,
            bound,
            scope,
            self._clock(),
        )
        items = tuple(
            (
                row
                if row.error_code is None or _NEUTRAL.fullmatch(row.error_code)
                else replace(row, error_code="unrecognized_error")
            )
            for row in found.items
        )
        return replace(found, items=items)


class GetQuota:
    def __init__(self, queries: DataQueries, policy: QuotaPolicy, clock: Clock) -> None:
        self._queries = queries
        self._policy = policy
        self._clock = clock

    def execute(self, provider: str) -> Quota:
        now = self._clock()
        used = self._queries.quota_usage(provider, LEDGER_ACCOUNT, now)
        observed = None
        if used.observed_at is not None:
            observed = ObservedQuota(
                used.observed_at, used.daily_remaining, used.minute_remaining
            )
        latest = used.latest_attempt_at
        scope = Scope(
            int(latest is not None), 0, None, latest, (provider,) if latest else ()
        )
        return Quota(
            provider,
            now.date().isoformat(),
            used.attempted_utc_day,
            self._policy.daily_budget,
            self._policy.per_minute_budget,
            used.attempted_last_24h,
            used.attempted_last_minute,
            max(0, self._policy.daily_budget - used.attempted_last_24h),
            used.blocked_until,
            observed,
            latest,
            scope.sources,
            freshness_of(scope, now),
        )
