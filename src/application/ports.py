from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol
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


Params = Mapping[str, int]


class RunState(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    STOPPED = "stopped"
    FAILED = "failed"


class PayloadSource(StrEnum):
    API = "api"
    LOCAL_IMPORT = "local_import"


@dataclass(frozen=True)
class FetchedPayload:
    """A provider answer, not yet validated."""

    response: Any
    results: int
    page_total: int
    observed_at: datetime


@dataclass(frozen=True)
class RawPayload:
    provider: str
    endpoint: str
    params: Params
    observed_at: datetime
    source: PayloadSource
    results: int
    response: list[Any]


@dataclass(frozen=True)
class LocalSeasonFile:
    name: str
    params: Params
    fetched: FetchedPayload | None  # None when the file cannot be read


class SeasonFixturesPort(Protocol):
    name: str
    endpoint: str

    def fetch(self, params: Params) -> FetchedPayload: ...


class RawPayloadStore(Protocol):
    def start_run(self, provider: str, command: str) -> UUID: ...

    def finish_run(
        self,
        run_id: UUID,
        state: RunState,
        request_count: int,
        stored_count: int,
        error_code: str | None = None,
    ) -> None:
        """error_code is a class name, never provider text."""
        ...

    def stored_params(self, provider: str, endpoint: str) -> list[dict[str, Any]]: ...

    def save(self, run_id: UUID, payload: RawPayload) -> bool:
        """Commit one payload. False when identical content is already stored."""
        ...
