"""Download or import season fixtures into the raw payload store."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from src.application.errors import (
    DailyLimitReached,
    ProviderContractError,
    QuotaExceeded,
    RateLimited,
)
from src.application.ports import (
    FetchedPayload,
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


@dataclass(frozen=True)
class SeasonRequest:
    competition: str
    season: int
    params: Params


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


def validate_season(fetched: FetchedPayload, params: Params) -> list[Any]:
    """The rows of one complete season, or ProviderContractError."""
    rows = fetched.response
    if fetched.page_total != 1:
        raise ProviderContractError("Season answer is paginated")
    if not isinstance(rows, list) or not rows or fetched.results != len(rows):
        raise ProviderContractError("Season answer is empty or incomplete")
    if len({_fixture_id(row, params) for row in rows}) != len(rows):
        raise ProviderContractError("Repeated fixture id")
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
        try:
            while done < len(pending):
                params = pending[done].params
                try:
                    fetched = self._provider.fetch(params)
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
                rows = validate_season(fetched, params)
                stored += self._store.save(
                    run_id,
                    RawPayload(
                        self._provider.name,
                        self._provider.endpoint,
                        params,
                        fetched.observed_at,
                        PayloadSource.API,
                        fetched.results,
                        rows,
                    ),
                )
                done += 1
                waits = 0
        except (QuotaExceeded, RateLimited, DailyLimitReached) as error:
            state, retry_at = RunState.STOPPED, error.retry_at
        except Exception as error:
            state, error_code = RunState.FAILED, type(error).__name__
        self._store.finish_run(run_id, state, requests, stored, error_code)
        return RunReport(
            run_id,
            state,
            requests,
            stored,
            tuple(pending[done:]),
            retry_at,
            error_code,
        )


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
                rows = validate_season(file.fetched, file.params)
            except ProviderContractError:
                invalid.append(file.name)
                continue
            payload = RawPayload(
                provider,
                endpoint,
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
