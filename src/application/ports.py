from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID

from src.domain.features import FeatureRequest, ResultRevision
from src.domain.fixtures import NormalisedFixture
from src.domain.in_play import InPlayForecast
from src.domain.live import LiveContent
from src.domain.match_detail import MatchRow, SnapshotKind
from src.domain.quota import Purpose, RequestOutcome


class ReadinessPort(Protocol):
    def is_ready(self) -> bool: ...


class QuotaLedgerPort(Protocol):
    def reserve(self, endpoint: str, purpose: Purpose = Purpose.GENERAL) -> UUID:
        """Atomically check and record one attempt, before it is sent.

        The global budgets apply to every purpose, and no purpose may spend the
        share of another. Raises QuotaExceeded, recording nothing. Reservations
        are never refunded.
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


# Text only for the live and date queries: "all", "39-140", "2027-01-02".
Params = Mapping[str, int | str]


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


@dataclass(frozen=True)
class LiveReading:
    """One match of a live answer, by the provider's fixture id."""

    external_id: str
    content: LiveContent


@dataclass(frozen=True)
class LiveBatch:
    readings: tuple[LiveReading, ...]
    rejected: tuple[RejectedRow, ...]


@dataclass(frozen=True)
class LiveSighting:
    """What one poll saw. The payload must already be in bronze."""

    provider: str
    params: Params  # of the request, as stored in bronze
    observed_at: datetime
    readings: tuple[LiveReading, ...]


@dataclass(frozen=True)
class LiveRecord:
    observations: int  # sightings added
    states: int  # revisions added
    unknown: tuple[str, ...]  # external ids without a fixture in silver


class LiveStorePort(Protocol):
    def record(self, sighting: LiveSighting) -> LiveRecord:
        """One transaction. Recording the same sighting again changes nothing."""
        ...


@dataclass(frozen=True)
class PendingState:
    """A live state without a prediction, and what is known about its match."""

    content: LiveContent
    minute_regressed: bool
    expected: tuple[float, float] | None  # goals of the pre-match M3
    cup: bool


class LivePredictionPort(Protocol):
    def predict(
        self,
        version_id: str,
        calculate: Callable[[PendingState], InPlayForecast],
    ) -> int | None:
        """Store and announce one prediction per pending state, in one
        transaction. None, and nothing stored, when the version is not registered.
        A state whose calculation fails stays pending without holding back the
        others; its error is raised once they are stored.
        """
        ...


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


TARGET = "result_90"
PHASE = "pre_match"
IN_PLAY_PHASE = "in_play"
LEDGER_ACCOUNT = "default"  # the one quota account in use


class ModelState(StrEnum):
    CANDIDATE = "candidate"
    CHAMPION = "champion"
    RETIRED = "retired"


class PromotionKind(StrEnum):
    PROMOTION = "promotion"
    ROLLBACK = "rollback"


@dataclass(frozen=True)
class ModelVersion:
    """One model of one evaluation, with M0 as its fallback."""

    version_id: str
    family: str
    hyperparameters: Mapping[str, Any]
    fallback_hyperparameters: Mapping[str, Any]
    chosen_by_rule: bool
    feature_version: str
    schema_sha256: str
    dataset_sha256: str
    model_source_sha256: str
    evaluation_sha256: str
    artifact_path: str  # relative to the registry folder
    artifact_sha256: str
    code_revision: str
    mlflow_run_id: str | None = None
    state: ModelState = ModelState.CANDIDATE
    target: str = TARGET
    phase: str = PHASE
    created_at: datetime | None = None


@dataclass(frozen=True)
class ModelMetric:
    split: str
    segment: str
    metric: str
    value: float | None
    n: int
    low: float | None
    high: float | None


@dataclass(frozen=True)
class Promotion:
    previous_version_id: str | None
    version_id: str
    kind: PromotionKind
    reason: str
    against_rule: bool
    target: str = TARGET
    phase: str = PHASE
    promoted_at: datetime | None = None


class RegistryTransaction(Protocol):
    """One target and phase, locked: what it reads cannot change under it."""

    def version(self, version_id: str) -> ModelVersion | None: ...

    def champion(self) -> ModelVersion | None: ...

    def history(self) -> list[Promotion]:
        """Oldest first."""
        ...

    def apply(self, change: Promotion) -> None:
        """Retire the previous champion, crown the new one and record it."""
        ...


class ModelRegistryPort(Protocol):
    def add(
        self, entries: Sequence[tuple[ModelVersion, Sequence[ModelMetric]]]
    ) -> list[str]:
        """All or nothing, as candidates. Returns the ids that are new."""
        ...

    def locked(
        self, target: str, phase: str
    ) -> AbstractContextManager[RegistryTransaction]: ...

    def champion(self, target: str, phase: str) -> ModelVersion | None: ...

    def versions(self) -> list[ModelVersion]: ...

    def history(self, target: str, phase: str) -> list[Promotion]: ...

    def metrics(self, segment: str, metric: str, split: str) -> dict[str, ModelMetric]:
        """One metric of one split, for every version that has it."""
        ...

    def add_metrics(self, entries: Mapping[str, Sequence[ModelMetric]]) -> list[str]:
        """Add a split a version does not have yet; nothing is overwritten.

        Returns the versions whose stored rows differ: theirs are kept.
        """
        ...


@dataclass(frozen=True)
class EvaluationRun:
    """One finished evaluation as experiment history."""

    evaluation_sha256: str
    params: Mapping[str, str]
    metrics: Mapping[str, float]
    files: Sequence[Path]  # logged under their own names


class RunTrackerPort(Protocol):
    def log(self, run: EvaluationRun) -> tuple[str, bool]:
        """(run id, whether it is new). One finished run per evaluation."""
        ...


@dataclass(frozen=True)
class SeasonOpening:
    """One decision to read a sealed season, and how that run ended."""

    season: str
    reason: str
    code_revision: str
    setup_sha256: str  # of everything frozen: versions, features, data and code
    champion_version_id: str
    repeat_reason: str | None = None  # another setup, or corrected data
    opening_id: int | None = None
    opened_at: datetime | None = None
    content_sha256: str | None = None  # of the finished run; None until then


class OpeningTransaction(Protocol):
    """One season, locked: nobody else can record an opening meanwhile."""

    def history(self) -> list[SeasonOpening]:
        """Oldest first."""
        ...

    def record(self, opening: SeasonOpening) -> SeasonOpening:
        """Append it and return it with its id and time."""
        ...

    def complete(self, opening_id: int, content_sha256: str) -> None:
        """Append the outcome of the run of one opening."""
        ...


class OpeningLedgerPort(Protocol):
    def locked(self, season: str) -> AbstractContextManager[OpeningTransaction]:
        """What happens inside is committed when the block ends."""
        ...

    def history(self, season: str) -> list[SeasonOpening]: ...


@dataclass(frozen=True)
class PublishedPrediction:
    """One row of a final evaluation, with where it came from."""

    fixture_id: int
    league: str  # provider's ids, to check the fixture is still the same match
    season: str
    version_id: str
    cutoff_at: datetime
    kickoff_at: datetime
    probabilities: tuple[float, float, float]  # home, draw, away; uncalibrated
    expected_goals: tuple[float, float] | None
    rho: float | None  # only with a matrix
    matrix: list[list[float]] | None  # [home goals][away goals]
    tail: float | None
    warnings: tuple[str, ...]
    block: str
    params_sha256: str
    from_registered_artifact: bool  # the registered version holds these parameters
    evaluation_sha256: str


@dataclass(frozen=True)
class Publication:
    rows: Mapping[str, int]  # per version id
    new: int


class PredictionStorePort(Protocol):
    def publish(self, rows: Sequence[PublishedPrediction], *, write: bool) -> int:
        """All or nothing, insert only. Returns how many are not stored yet.

        Raises RegistryError when a fixture is not that match, or a stored
        prediction of the same key holds something else.
        """
        ...


@dataclass(frozen=True)
class UpcomingCandidate:
    """A league match around the calculation instant, with its current revision."""

    fixture_id: int
    league: str  # the provider's id
    stage: str
    status: str
    has_score: bool
    kickoff: datetime
    home: int
    away: int
    home_name: str
    away_name: str


@dataclass(frozen=True)
class UpcomingInputs:
    """Everything one calculation reads, from a single look at the database."""

    instant: datetime  # the database clock, taken before reading
    revisions: Sequence[ResultRevision]
    calendar: Mapping[tuple[str, str], frozenset[int]]
    requests: Sequence[FeatureRequest]  # every league match of the seasons fitted
    candidates: Sequence[UpcomingCandidate]
    overdue_leagues: frozenset[str]  # with a past match still without result
    versions: Sequence[ModelVersion]


@dataclass(frozen=True)
class UpcomingPrediction:
    fixture_id: int
    version_id: str
    computed_at: datetime
    kickoff_at: datetime
    probabilities: tuple[float, ...]  # home, draw, away
    baseline: tuple[float, ...]  # league frequencies of the same fit
    expected_goals: tuple[float, float] | None
    rho: float | None  # only with a matrix
    matrix: list[list[float]] | None
    tail: float | None
    trained_through: datetime | None  # last result used of the league
    trained_matches: int
    inputs_sha256: str
    code_revision: str | None
    warnings: tuple[str, ...]


class UpcomingSourcePort(Protocol):
    def read(self) -> UpcomingInputs: ...


class UpcomingStorePort(Protocol):
    def append(self, rows: Sequence[UpcomingPrediction]) -> dict[int, str]:
        """Each fixture all or nothing. Returns why each refused one was not."""
        ...


@dataclass(frozen=True)
class CardInputs:
    """Everything one card forecast reads, from a single look at the database.

    Rows of revisions, current fixtures and sheets of every season served.
    """

    instant: datetime  # the database clock, taken before reading
    revisions: Sequence[Mapping[str, Any]]
    current: Sequence[Mapping[str, Any]]
    sheets: Sequence[Mapping[str, Any]]
    candidates: Sequence[UpcomingCandidate]
    names: Mapping[int, str] = field(default_factory=dict)  # of the players


@dataclass(frozen=True)
class CardStarter:
    player_id: int
    probability: float
    baseline: float  # the league share of booked starters of this venue


@dataclass(frozen=True)
class CardSide:
    expected_yellows: float
    league_mean: float  # of this venue
    sheet_fixture_id: int | None  # where the probable eleven comes from
    sheet_kickoff_at: datetime | None
    starters: tuple[CardStarter, ...]  # most at risk first


@dataclass(frozen=True)
class CardForecast:
    fixture_id: int
    version: str
    computed_at: datetime
    kickoff_at: datetime
    home: CardSide
    away: CardSide
    league_red_rate: float  # share of team-matches with a red card
    trained_team_matches: int  # of the league, with card data
    trained_through: datetime | None
    inputs_sha256: str
    code_revision: str | None
    warnings: tuple[str, ...]


class CardSourcePort(Protocol):
    def read(self) -> CardInputs: ...


class CardStorePort(Protocol):
    def append(self, rows: Sequence[CardForecast]) -> dict[int, str]:
        """Returns why each refused fixture was not stored."""
        ...
