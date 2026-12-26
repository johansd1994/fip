"""Ingestion runs and quota ledger, without payloads or request parameters."""

from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import Engine, text

from src.adapters.db.read_engine import snapshot
from src.application.queries.common import Scope
from src.application.queries.data import QuotaUsage, RunFilters, RunRow
from src.domain.quota import DAILY_WINDOW, MINUTE_WINDOW

_FILTERS = """
    (CAST(:provider AS text) IS NULL OR provider = :provider)
    AND (CAST(:state AS text) IS NULL OR state = :state)
"""

_RUNS = f"""
SELECT run_id::text, provider, command, state, started_at, finished_at,
    request_count, stored_count, error_code
FROM metadata.ingestion_runs
WHERE {_FILTERS}
    AND (CAST(:after_start AS timestamptz) IS NULL
        OR (started_at, run_id) < (:after_start, CAST(:after_id AS uuid)))
ORDER BY started_at DESC, run_id DESC
LIMIT :limit
"""

_RUNS_SCOPE = f"""
SELECT count(*), count(*) FILTER (WHERE state = 'running'),
    min(started_at) FILTER (WHERE state = 'running'),
    max(coalesce(finished_at, started_at)), array_agg(DISTINCT provider)
FROM metadata.ingestion_runs
WHERE {_FILTERS}
"""

_OWNER = "provider = :provider AND account_alias = :account"

_USAGE = f"""
SELECT
    count(*) FILTER (WHERE attempted_at >= :midnight),
    count(*) FILTER (WHERE attempted_at >= :day),
    count(*) FILTER (WHERE attempted_at >= :minute),
    max(blocked_until) FILTER (WHERE blocked_until > :now),
    max(attempted_at)
FROM metadata.quota_ledger
WHERE {_OWNER}
"""

_OBSERVED = f"""
SELECT attempted_at, daily_remaining, minute_remaining
FROM metadata.quota_ledger
WHERE {_OWNER} AND (daily_remaining IS NOT NULL OR minute_remaining IS NOT NULL)
ORDER BY attempted_at DESC
LIMIT 1
"""


class PostgresDataQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_runs(
        self, filters: RunFilters, after: tuple[datetime, str] | None, limit: int
    ) -> tuple[Sequence[RunRow], Scope]:
        params = asdict(filters)
        started, run_id = after or (None, None)
        keyset = {"after_start": started, "after_id": run_id, "limit": limit}
        with snapshot(self._engine) as connection:
            found = connection.execute(text(_RUNS), params | keyset).all()
            total, running, oldest, latest, providers = connection.execute(
                text(_RUNS_SCOPE), params
            ).one()
        scope = Scope(total, running, oldest, latest, tuple(providers or ()))
        return [RunRow(*row) for row in found], scope

    def quota_usage(self, provider: str, account: str, now: datetime) -> QuotaUsage:
        params = {
            "provider": provider,
            "account": account,
            "now": now,
            "midnight": now.replace(hour=0, minute=0, second=0, microsecond=0),
            "day": now - DAILY_WINDOW,
            "minute": now - MINUTE_WINDOW,
        }
        with snapshot(self._engine) as connection:
            usage = connection.execute(text(_USAGE), params).one()
            seen = connection.execute(text(_OBSERVED), params).first()
        return QuotaUsage(*usage, *(seen or (None, None, None)))
