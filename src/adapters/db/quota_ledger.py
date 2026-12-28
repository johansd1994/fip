import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, text

from src.application.errors import QuotaExceeded
from src.domain.quota import (
    DAILY_WINDOW,
    Attempt,
    Purpose,
    QuotaPolicy,
    RequestOutcome,
    UsageSnapshot,
    decide,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _lock_key(provider: str, account_alias: str) -> int:
    digest = hashlib.sha256(f"quota\0{provider}\0{account_alias}".encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


class PostgresQuotaLedger:
    def __init__(
        self,
        engine: Engine,
        policy: QuotaPolicy,
        provider: str,
        account_alias: str,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._policy = policy
        self._owner = {"provider": provider, "account_alias": account_alias}
        self._lock_key = _lock_key(provider, account_alias)
        self._clock = clock

    def reserve(self, endpoint: str, purpose: Purpose = Purpose.GENERAL) -> UUID:
        # Each statement must see rows committed while waiting for the lock, and
        # the lock must last until commit: neither holds under other isolations.
        # Set on the connection: engine-level options do not override reliably.
        with (
            self._engine.connect().execution_options(
                isolation_level="READ COMMITTED"
            ) as connection,
            connection.begin(),
        ):
            connection.execute(text("SET LOCAL synchronous_commit = on"))
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": self._lock_key}
            )
            now = self._clock()  # read under the lock so attempts stay ordered
            usage = self._read(connection, now)
            decision = decide(self._policy, usage, now, purpose)
            if decision.reason is not None:
                raise QuotaExceeded(decision.reason, decision.retry_at)
            request_id = uuid4()
            connection.execute(
                text(
                    "INSERT INTO metadata.quota_ledger "
                    "(request_id, provider, account_alias, endpoint, attempted_at, "
                    "purpose) VALUES (:request_id, :provider, :account_alias, "
                    ":endpoint, :now, :purpose)"
                ),
                {
                    **self._owner,
                    "request_id": request_id,
                    "endpoint": endpoint,
                    "now": now,
                    "purpose": purpose.value,
                },
            )
        return request_id

    def usage(self) -> UsageSnapshot:
        """What a reservation would be decided on, without making one."""
        with self._engine.connect() as connection:
            return self._read(connection, self._clock())

    def _read(self, connection: Connection, now: datetime) -> UsageSnapshot:
        attempts = connection.execute(
            text(
                "SELECT attempted_at, outcome, daily_remaining, minute_remaining, "
                "purpose FROM metadata.quota_ledger "
                "WHERE provider = :provider AND account_alias = :account_alias "
                "AND attempted_at >= :since"
            ),
            {**self._owner, "since": now - DAILY_WINDOW},
        ).all()
        blocked_until = connection.execute(
            text(
                "SELECT max(blocked_until) FROM metadata.quota_ledger "
                "WHERE provider = :provider AND account_alias = :account_alias "
                "AND blocked_until > :now"
            ),
            {**self._owner, "now": now},
        ).scalar_one()
        return UsageSnapshot(
            attempts=tuple(
                Attempt(
                    row.attempted_at,
                    row.outcome != RequestOutcome.RESERVED,
                    row.daily_remaining,
                    row.minute_remaining,
                    Purpose(row.purpose),
                )
                for row in attempts
            ),
            blocked_until=blocked_until,
        )

    def complete(
        self,
        reservation_id: UUID,
        outcome: RequestOutcome,
        http_status: int | None = None,
        daily_remaining: int | None = None,
        minute_remaining: int | None = None,
        blocked_until: datetime | None = None,
    ) -> None:
        with self._engine.begin() as connection:
            result = connection.execute(
                text(
                    "UPDATE metadata.quota_ledger SET completed_at = :completed_at, "
                    "outcome = :outcome, http_status = :http_status, "
                    "daily_remaining = :daily_remaining, "
                    "minute_remaining = :minute_remaining, "
                    "blocked_until = :blocked_until "
                    "WHERE request_id = :request_id AND provider = :provider "
                    "AND account_alias = :account_alias"
                ),
                {
                    **self._owner,
                    "request_id": reservation_id,
                    "completed_at": self._clock(),
                    "outcome": outcome.value,
                    "http_status": http_status,
                    "daily_remaining": daily_remaining,
                    "minute_remaining": minute_remaining,
                    "blocked_until": blocked_until,
                },
            )
            if result.rowcount != 1:
                raise LookupError("Unknown quota reservation")
