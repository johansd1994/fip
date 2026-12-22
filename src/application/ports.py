from datetime import datetime
from typing import Protocol
from uuid import UUID

from src.domain.quota import RequestOutcome


class ReadinessPort(Protocol):
    def is_ready(self) -> bool: ...


class QuotaLedgerPort(Protocol):
    def reserve(self, endpoint: str) -> UUID:
        """Atomically check and record one attempt, before it is sent.

        Raises QuotaExceeded, recording nothing. Reservations are never refunded.
        """
        ...

    def complete(
        self,
        reservation_id: UUID,
        outcome: RequestOutcome,
        http_status: int | None = None,
        daily_remaining: int | None = None,
        minute_remaining: int | None = None,
        blocked_until: datetime | None = None,
    ) -> None: ...
