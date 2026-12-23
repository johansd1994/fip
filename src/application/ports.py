from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol
from uuid import UUID

from src.domain.fixtures import NormalisedFixture
from src.domain.match_detail import MatchRow, SnapshotKind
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


class FileShape(StrEnum):
    """What a local file must look like to be stored."""

    SEASON_FIXTURES = "season_fixtures"
    SEASON_INJURIES = "season_injuries"
    FIXTURE_DETAIL = "fixture_detail"
    FIXTURE_EVENTS = "fixture_events"  # a match may have none


@dataclass(frozen=True)
class LocalSeasonFile:
    name: str
    params: Params
    fetched: FetchedPayload | None  # None when the file cannot be read
    shape: FileShape = FileShape.SEASON_FIXTURES
    endpoint: str | None = None  # None: the endpoint given to the import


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


@dataclass(frozen=True)
class RejectedRow:
    row_index: int | None  # None when the whole payload is rejected
    rule_id: str
    reason: str  # field names only


@dataclass(frozen=True)
class RowWarning:
    row_index: int
    rule_id: str


@dataclass(frozen=True)
class FixtureBatch:
    fixtures: tuple[NormalisedFixture, ...]
    rejected: tuple[RejectedRow, ...]
    warnings: tuple[RowWarning, ...]
    row_count: int
    row_indexes: Mapping[str, int]  # fixture external id to row


@dataclass(frozen=True)
class StoredPayload:
    payload_id: UUID
    observed_at: datetime
    params: Mapping[str, Any]
    results: int
    response: Any


@dataclass(frozen=True)
class SnapshotBatch:
    """Rows of one complete picture of a fixture, or of a season's injuries."""

    kind: SnapshotKind
    rows: tuple[MatchRow, ...]
    rejected: tuple[RejectedRow, ...]
    warnings: tuple[RowWarning, ...]
    row_count: int


class RowBatch(Protocol):
    @property
    def rejected(self) -> tuple[RejectedRow, ...]: ...

    @property
    def warnings(self) -> tuple[RowWarning, ...]: ...

    @property
    def row_count(self) -> int: ...


class RowParserPort(Protocol):
    endpoint: str
    version: str
    rules: tuple[tuple[str, str], ...]  # (rule_id, severity)

    def parse(
        self, response: object, params: Mapping[str, Any], results: int
    ) -> RowBatch: ...


@dataclass(frozen=True)
class PublishResult:
    created: int  # fixtures or players
    added: int  # revisions or snapshot rows
    quarantined: int
    mapping_reviews: int


class SilverStorePort(Protocol):
    def pending_payload_ids(
        self, provider: str, endpoint: str, parser_version: str
    ) -> list[UUID]:
        """Not yet transformed by this parser, oldest observation first."""
        ...

    def load_payload(self, payload_id: UUID) -> StoredPayload: ...

    def publish(
        self,
        run_id: UUID,
        provider: str,
        parser: RowParserPort,
        payload: StoredPayload,
        batch: Any,
    ) -> PublishResult | None:
        """One transaction. None when another run already transformed it."""
        ...
