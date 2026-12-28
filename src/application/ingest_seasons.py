"""Download or import season fixtures into the raw payload store."""

import math
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from src.application.errors import (
    DailyLimitReached,
    ProviderContractError,
    ProviderPlanError,
    QuotaExceeded,
    RateLimited,
)
from src.application.ports import (
    FetchedPayload,
    FileShape,
    LocalSeasonFile,
    Params,
    PayloadSource,
    RawPayload,
    RawPayloadStore,
    RunState,
    SeasonFixturesPort,
)
from src.domain.quota import DenialReason

_MINUTE_REASONS = frozenset(
    {DenialReason.PER_MINUTE_BUDGET, DenialReason.PROVIDER_MINUTE_REMAINING}
)
_MAX_WAITS_PER_SEASON = 5
# Sleep a little past retry_at so an early wake does not burn another wait.
_WAIT_MARGIN_SECONDS = 1.0
# A changed provider contract must not burn the quota on every season.
_MAX_CONSECUTIVE_REJECTIONS = 3
# Far above any real payload, far below what the database parser can take.
_MAX_DEPTH = 100
# PostgreSQL jsonb accepts neither NUL nor unpaired surrogates.
_UNSTORABLE_TEXT = re.compile("[\\x00\\ud800-\\udfff]")


@dataclass(frozen=True)
class SeasonRequest:
    competition: str
    season: int
    params: Params


@dataclass(frozen=True)
class RejectedSeason:
    competition: str
    season: int
    error: str  # exception class name only


@dataclass(frozen=True)
class RunReport:
    run_id: UUID
    state: RunState
    # Season fetches that the quota guard did not refuse; HTTP retries and
    # minute waits are not counted.
    request_count: int
    stored_count: int
    pending: tuple[SeasonRequest, ...]
    retry_at: datetime | None = None
    error_code: str | None = None
    rejected: tuple[RejectedSeason, ...] = ()


@dataclass(frozen=True)
class ImportReport:
    stored_count: int
    duplicate_count: int
    invalid: tuple[str, ...]


def plan_pending(
    competitions: Sequence[str],
    seasons: Sequence[int],
    params_for: Callable[[str, int], Params],
    stored: Iterable[Mapping[str, Any]],
) -> tuple[SeasonRequest, ...]:
    """Seasons not stored yet: newest season first, then competition order."""
    done = [dict(params) for params in stored]
    requests = (
        SeasonRequest(competition, season, params_for(competition, season))
        for season in sorted(seasons, reverse=True)
        for competition in competitions
    )
    return tuple(r for r in requests if dict(r.params) not in done)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _fixture_id(row: object, params: Params) -> int:
    if isinstance(row, dict):
        league, fixture = row.get("league"), row.get("fixture")
        if (
            isinstance(league, dict)
            and isinstance(fixture, dict)
            and _is_int(league.get("id"))
            and league["id"] == params["league"]
            and _is_int(league.get("season"))
            and league["season"] == params["season"]
            and _is_int(fixture.get("id"))
        ):
            return fixture["id"]
    raise ProviderContractError("Unexpected fixture row")


def _ensure_storable(value: object) -> None:
    """Reject parsed JSON that cannot be stored, whatever its source."""
    stack = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > _MAX_DEPTH:
            raise ProviderContractError("Content is nested too deeply")
        if isinstance(item, str):
            if _UNSTORABLE_TEXT.search(item):
                raise ProviderContractError("Text holds unstorable characters")
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise ProviderContractError("Number is not finite")
        elif isinstance(item, dict):
            stack.extend((part, depth + 1) for pair in item.items() for part in pair)
        elif isinstance(item, list):
            stack.extend((part, depth + 1) for part in item)


def _complete_rows(fetched: FetchedPayload) -> list[Any]:
    rows = fetched.response
    if fetched.page_total != 1:
        raise ProviderContractError("Answer is paginated")
    if not isinstance(rows, list) or fetched.results != len(rows):
        raise ProviderContractError("Answer is incomplete")
    return rows


def storable_rows(fetched: FetchedPayload) -> list[Any]:
    """A complete, unpaginated answer that the database can hold, maybe empty."""
    rows = _complete_rows(fetched)
    _ensure_storable(rows)
    return rows


def validate_season(fetched: FetchedPayload, params: Params) -> list[Any]:
    """The rows of one complete season, or ProviderContractError."""
    rows = fetched.response
    if fetched.page_total != 1:
        raise ProviderContractError("Season answer is paginated")
    if not isinstance(rows, list) or not rows or fetched.results != len(rows):
        raise ProviderContractError("Season answer is empty or incomplete")
    if len({_fixture_id(row, params) for row in rows}) != len(rows):
        raise ProviderContractError("Repeated fixture id")
    _ensure_storable(rows)
    return rows


class IngestSeasons:
    def __init__(
        self,
        store: RawPayloadStore,
        provider: SeasonFixturesPort,
        *,
        sleep: Callable[[float], None],
        clock: Callable[[], datetime],
    ) -> None:
        self._store = store
        self._provider = provider
        self._sleep = sleep
        self._clock = clock

    def execute(self, pending: Sequence[SeasonRequest], command: str) -> RunReport:
        run_id = self._store.start_run(self._provider.name, command)
        requests = stored = done = waits = 0
        state, retry_at, error_code = RunState.SUCCEEDED, None, None
        rejected: list[RejectedSeason] = []
        consecutive = 0
        try:
            while done < len(pending) and consecutive < _MAX_CONSECUTIVE_REJECTIONS:
                request = pending[done]
                try:
                    try:
                        fetched = self._provider.fetch(request.params)
                    except QuotaExceeded as error:
                        if (
                            error.reason not in _MINUTE_REASONS
                            or error.retry_at is None
                            or waits == _MAX_WAITS_PER_SEASON
                        ):
                            raise
                        waits += 1
                        delay = (error.retry_at - self._clock()).total_seconds()
                        self._sleep(max(delay, 0.0) + _WAIT_MARGIN_SECONDS)
                        continue
                    except Exception:
                        requests += 1
                        raise
                    requests += 1
                    rows = validate_season(fetched, request.params)
                except (ProviderPlanError, ProviderContractError) as error:
                    rejected.append(
                        RejectedSeason(
                            request.competition, request.season, type(error).__name__
                        )
                    )
                    consecutive += 1
                else:
                    stored += self._store.save(
                        run_id,
                        RawPayload(
                            self._provider.name,
                            self._provider.endpoint,
                            request.params,
                            fetched.observed_at,
                            PayloadSource.API,
                            fetched.results,
                            rows,
                        ),
                    )
                    consecutive = 0
                done += 1
                waits = 0
        except (QuotaExceeded, RateLimited, DailyLimitReached) as error:
            state, retry_at = RunState.STOPPED, error.retry_at
        except Exception as error:
            state, error_code = RunState.FAILED, type(error).__name__
        # A quota stop or a fatal error explains the end of the run better.
        if rejected and state is RunState.SUCCEEDED:
            state, error_code = RunState.FAILED, rejected[0].error
        self._store.finish_run(run_id, state, requests, stored, error_code)
        return RunReport(
            run_id,
            state,
            requests,
            stored,
            tuple(pending[done:]),
            retry_at,
            error_code,
            tuple(rejected),
        )


def validate_injuries(fetched: FetchedPayload, params: Params) -> list[Any]:
    """The rows of one season of injuries, or ProviderContractError."""
    rows = _complete_rows(fetched)
    for row in rows:
        league = row.get("league") if isinstance(row, dict) else None
        if not (
            isinstance(league, dict)
            and _is_int(league.get("id"))
            and _is_int(league.get("season"))
            and (league["id"], league["season"]) == (params["league"], params["season"])
        ):
            raise ProviderContractError("Unexpected injury row")
    if not rows:
        raise ProviderContractError("Injury answer is empty")
    _ensure_storable(rows)
    return rows


def validate_detail(fetched: FetchedPayload, *, may_be_empty: bool) -> list[Any]:
    """Team entries or events of one fixture, or ProviderContractError."""
    rows = _complete_rows(fetched)
    if not rows and not may_be_empty:
        raise ProviderContractError("Detail answer is empty")
    for row in rows:
        team = row.get("team") if isinstance(row, dict) else None
        if not (isinstance(team, dict) and _is_int(team.get("id"))):
            raise ProviderContractError("Unexpected detail row")
    _ensure_storable(rows)
    return rows


def _validate_file(
    shape: FileShape, fetched: FetchedPayload, params: Params
) -> list[Any]:
    if shape is FileShape.SEASON_FIXTURES:
        return validate_season(fetched, params)
    if shape is FileShape.SEASON_INJURIES:
        return validate_injuries(fetched, params)
    return validate_detail(fetched, may_be_empty=shape is FileShape.FIXTURE_EVENTS)


def import_seasons(
    store: RawPayloadStore,
    provider: str,
    endpoint: str,
    files: Iterable[LocalSeasonFile],
    command: str,
) -> ImportReport:
    """Store already downloaded seasons. Invalid files are skipped and reported."""
    run_id = store.start_run(provider, command)
    stored = duplicates = 0
    invalid: list[str] = []
    try:
        for file in files:
            try:
                if file.fetched is None:
                    raise ProviderContractError("Unreadable file")
                rows = _validate_file(file.shape, file.fetched, file.params)
            except ProviderContractError:
                invalid.append(file.name)
                continue
            payload = RawPayload(
                provider,
                file.endpoint or endpoint,
                file.params,
                file.fetched.observed_at,
                PayloadSource.LOCAL_IMPORT,
                file.fetched.results,
                rows,
            )
            if store.save(run_id, payload):
                stored += 1
            else:
                duplicates += 1
    except Exception as error:
        store.finish_run(run_id, RunState.FAILED, 0, stored, type(error).__name__)
        raise
    state = RunState.FAILED if invalid else RunState.SUCCEEDED
    error_code = ProviderContractError.__name__ if invalid else None
    store.finish_run(run_id, state, 0, stored, error_code)
    return ImportReport(stored, duplicates, tuple(invalid))
