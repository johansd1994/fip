"""API-Football v3 client. Every HTTP attempt is reserved in the quota ledger."""

import random
import re
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import SecretStr

from src.application.errors import (
    DailyLimitReached,
    ProviderAuthError,
    ProviderConfigError,
    ProviderContractError,
    ProviderError,
    ProviderHTTPError,
    ProviderPlanError,
    ProviderUnavailable,
    RateLimited,
)
from src.application.live_worker import FeedAnswer
from src.application.ports import FetchedPayload, QuotaLedgerPort
from src.domain.quota import Purpose, RequestOutcome

API_HOST = "v3.football.api-sports.io"
PROVIDER_NAME = "api_football"
FIXTURES_ENDPOINT = "fixtures"
INJURIES_ENDPOINT = "injuries"
EVENTS_ENDPOINT = "fixtures/events"
STATISTICS_ENDPOINT = "fixtures/statistics"
LINEUPS_ENDPOINT = "fixtures/lineups"
PLAYERS_ENDPOINT = "fixtures/players"
# Logical names: they reach /fixtures, but bronze keeps them apart so that the
# season parser never picks them up.
LIVE_ENDPOINT = "fixtures/live"
DATE_ENDPOINT = "fixtures/date"
_PATHS = {LIVE_ENDPOINT: FIXTURES_ENDPOINT, DATE_ENDPOINT: FIXTURES_ENDPOINT}
_LIVE_VALUE = re.compile(r"all|[0-9]+(-[0-9]+)*")
_DATE_VALUE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
LEAGUE_IDS = {
    "premier_league": 39,
    "la_liga": 140,
    "serie_a": 135,
    "ligue_1": 61,
    "bundesliga": 78,
    "uefa_champions_league": 2,
    "uefa_europa_league": 3,
}
ALLOWED_ENDPOINTS = frozenset(
    {
        "status",
        "leagues",
        "fixtures",
        "fixtures/events",
        "fixtures/statistics",
        "fixtures/lineups",
        "fixtures/players",
        "injuries",
        "sidelined",
        "teams",
        "players",
        "standings",
        "transfers",
        LIVE_ENDPOINT,
        DATE_ENDPOINT,
    }
)
_DEFAULT_RETRY_AFTER = 60
# The provider's daily quota resets every 24h, so no longer block is meaningful.
_RETRY_AFTER_CAP = timedelta(hours=24)
_MAX_INT = 2**31 - 1

Params = Mapping[str, str | int]


@dataclass(frozen=True)
class ProviderResponse:
    response: list[Any] | dict[str, Any]
    results: int
    page_current: int
    page_total: int
    observed_at: datetime


@dataclass(frozen=True)
class _Failure:
    error: ProviderError
    retryable: bool = False


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _digits(value: str, limit: int) -> int | None:
    """Value of an ASCII digit string, or None when it exceeds limit."""
    digits = value.lstrip("0") or "0"
    # Length first: int() raises on strings of more than 4300 digits.
    if len(digits) > len(str(limit)):
        return None
    number = int(digits)
    return number if number <= limit else None


def _remaining(value: str | None) -> int | None:
    if value is None or not value.isascii() or not value.isdigit():
        return None
    return _digits(value, _MAX_INT)


def _retry_at(value: str | None, now: datetime) -> datetime:
    value = (value or "").strip()
    latest = now + _RETRY_AFTER_CAP
    if value.isascii() and value.isdigit():
        seconds = _digits(value, int(_RETRY_AFTER_CAP.total_seconds()))
        return latest if seconds is None else now + timedelta(seconds=seconds)
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        # Clamp before converting: astimezone overflows near year 1 and 9999.
        if parsed >= latest:
            return latest
        return now if parsed <= now else parsed.astimezone(UTC)
    except Exception:  # untrusted header: no input may escape as an error
        return now + timedelta(seconds=_DEFAULT_RETRY_AFTER)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def live_params(leagues: tuple[int, ...] = ()) -> dict[str, str]:
    """Every match in play, or only those of some leagues."""
    return {"live": "-".join(map(str, leagues)) or "all"}


def date_params(day: date) -> dict[str, str]:
    return {"date": day.isoformat()}


def _is_date(value: str) -> bool:
    if not _DATE_VALUE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _check_params(endpoint: str, params: Params | None) -> None:
    """A logical endpoint takes its own parameter and nothing else."""
    if endpoint not in _PATHS:
        return
    name = "live" if endpoint == LIVE_ENDPOINT else "date"
    value = (params or {}).get(name)
    if set(params or {}) != {name} or not (
        isinstance(value, str)
        and (_LIVE_VALUE.fullmatch(value) if name == "live" else _is_date(value))
    ):
        raise ProviderConfigError(f"{endpoint} takes only a valid {name} parameter")


class ApiFootballClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: SecretStr,
        enabled: bool,
        ledger: QuotaLedgerPort,
        timeout: float = 15.0,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], datetime] = _utc_now,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        parts = urlsplit(base_url)
        # An exact netloc match rules out userinfo, lookalike hosts and odd ports.
        if (
            parts.scheme != "https"
            or parts.netloc not in (API_HOST, f"{API_HOST}:443")
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
        ):
            raise ProviderConfigError(f"base_url must be https://{API_HOST}")
        if max_retries < 0:
            raise ProviderConfigError("max_retries must not be negative")
        self._api_key = api_key
        self._enabled = enabled
        self._ledger = ledger
        self._max_retries = max_retries
        self._sleep = sleep
        self._clock = clock
        self._jitter = jitter
        self._http = httpx.Client(
            base_url=f"https://{API_HOST}",
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
        )

    def close(self) -> None:
        self._http.close()

    def get(
        self,
        endpoint: str,
        params: Params | None = None,
        purpose: Purpose = Purpose.GENERAL,
    ) -> ProviderResponse:
        self._check_usable(endpoint)
        _check_params(endpoint, params)
        retry = 0
        while True:
            result = self._attempt(endpoint, params, purpose)
            if isinstance(result, ProviderResponse):
                return result
            if not result.retryable or retry == self._max_retries:
                break
            self._sleep(2**retry + self._jitter())
            retry += 1
        # Raised outside any except block: httpx errors carry the key in their
        # request headers and must not be chained.
        raise result.error

    def get_all_pages(
        self,
        endpoint: str,
        params: Params | None = None,
        purpose: Purpose = Purpose.GENERAL,
    ) -> Iterator[ProviderResponse]:
        query = dict(params or {})
        query.pop("page", None)  # some endpoints reject an explicit first page
        page = 1
        while True:
            result = self.get(endpoint, query, purpose)
            if result.page_current != page:
                raise ProviderContractError("Provider pagination did not advance")
            yield result
            if page >= result.page_total:
                return
            page += 1
            query["page"] = page

    def _check_usable(self, endpoint: str) -> None:
        if not self._enabled:
            raise ProviderConfigError("API-Football is disabled")
        key = self._api_key.get_secret_value()
        if not key.strip():
            raise ProviderConfigError("API-Football key is empty")
        if not (key.isascii() and key.isprintable() and key == key.strip()):
            raise ProviderConfigError("API-Football key has invalid characters")
        if endpoint not in ALLOWED_ENDPOINTS:
            raise ProviderConfigError("Endpoint is not allowed")

    def _attempt(
        self, endpoint: str, params: Params | None, purpose: Purpose
    ) -> ProviderResponse | _Failure:
        """Run one reserved attempt."""
        reservation = self._ledger.reserve(endpoint, purpose=purpose)
        response: httpx.Response | RequestOutcome
        try:
            response = self._http.get(
                _PATHS.get(endpoint, endpoint),
                params=params,
                headers={"x-apisports-key": self._api_key.get_secret_value()},
            )
        except httpx.TimeoutException:
            response = RequestOutcome.TIMEOUT
        except httpx.TransportError:
            response = RequestOutcome.TRANSPORT_ERROR
        except httpx.HTTPError:
            response = RequestOutcome.CONTRACT_ERROR

        if isinstance(response, RequestOutcome):
            self._ledger.complete(reservation, response)
            if response is RequestOutcome.CONTRACT_ERROR:
                return _Failure(ProviderContractError("Unreadable response"))
            error = ProviderUnavailable(f"Request failed: {response.value}")
            return _Failure(error, retryable=True)

        now = self._clock()
        status = response.status_code
        blocked_until = None
        result: ProviderResponse | _Failure
        if status == 200:
            outcome, result, blocked_until = self._parse(response, now)
        elif status == 429:
            outcome = RequestOutcome.RATE_LIMITED
            blocked_until = _retry_at(response.headers.get("retry-after"), now)
            result = _Failure(RateLimited(blocked_until))
        elif status in (401, 403):
            outcome = RequestOutcome.AUTH_ERROR
            message = f"Provider rejected the credentials ({status})"
            result = _Failure(ProviderAuthError(message))
        else:
            outcome = RequestOutcome.HTTP_ERROR
            result = _Failure(ProviderHTTPError(status), retryable=status >= 500)

        self._ledger.complete(
            reservation,
            outcome,
            http_status=status,
            daily_remaining=_remaining(
                response.headers.get("x-ratelimit-requests-remaining")
            ),
            minute_remaining=_remaining(response.headers.get("x-ratelimit-remaining")),
            blocked_until=blocked_until,
        )
        return result

    def _parse(
        self, response: httpx.Response, now: datetime
    ) -> tuple[RequestOutcome, ProviderResponse | _Failure, datetime | None]:
        broken = (
            RequestOutcome.CONTRACT_ERROR,
            _Failure(ProviderContractError("Malformed provider envelope")),
            None,
        )
        try:
            body = response.json()
        except (ValueError, RecursionError):
            return broken
        if not isinstance(body, dict) or not isinstance(
            body.get("errors"), list | dict
        ):
            return broken

        # Error values are provider free text and are deliberately not propagated.
        errors = body["errors"]
        if errors:
            keys = errors if isinstance(errors, dict) else {}
            if "requests" in keys:
                until = now + timedelta(hours=24)
                failure = _Failure(DailyLimitReached(until))
                return RequestOutcome.QUOTA_EXHAUSTED, failure, until
            if "rateLimit" in keys:
                until = now + timedelta(seconds=_DEFAULT_RETRY_AFTER)
                failure = _Failure(RateLimited(until))
                return RequestOutcome.RATE_LIMITED, failure, until
            if "token" in keys:
                failure = _Failure(ProviderAuthError("Provider rejected the token"))
                return RequestOutcome.AUTH_ERROR, failure, None
            if "plan" in keys:
                message = "Provider plan does not cover this request"
                failure = _Failure(ProviderPlanError(message))
                return RequestOutcome.PROVIDER_ERROR, failure, None
            failure = _Failure(ProviderError("Provider reported errors"))
            return RequestOutcome.PROVIDER_ERROR, failure, None

        paging = body.get("paging")
        data = body.get("response")
        if not (
            isinstance(paging, dict)
            and _is_int(paging.get("current"))
            and _is_int(paging.get("total"))
            and _is_int(body.get("results"))
            and isinstance(data, list | dict)
        ):
            return broken
        result = ProviderResponse(
            data, body["results"], paging["current"], paging["total"], now
        )
        return RequestOutcome.SUCCESS, result, None


def season_params(competition: str, season: int) -> dict[str, int]:
    return {"league": LEAGUE_IDS[competition], "season": season}


class ApiFootballSeasonFixtures:
    """SeasonFixturesPort over the guarded client."""

    name = PROVIDER_NAME
    endpoint = FIXTURES_ENDPOINT

    def __init__(self, client: ApiFootballClient) -> None:
        self._client = client

    def fetch(self, params: Params) -> FetchedPayload:
        result = self._client.get(self.endpoint, params)
        return FetchedPayload(
            result.response, result.results, result.page_total, result.observed_at
        )


class ApiFootballLiveFeed:
    """LiveFeed over the guarded client: live spends its own share."""

    def __init__(self, client: ApiFootballClient, name: str = PROVIDER_NAME) -> None:
        self._client = client
        self.name = name

    def live(self) -> FeedAnswer:
        return self._ask(LIVE_ENDPOINT, live_params(), Purpose.LIVE)

    def day(self, day: date) -> FeedAnswer:
        return self._ask(DATE_ENDPOINT, date_params(day), Purpose.GENERAL)

    def _ask(
        self, endpoint: str, params: dict[str, str], purpose: Purpose
    ) -> FeedAnswer:
        result = self._client.get(endpoint, params, purpose)
        fetched = FetchedPayload(
            result.response, result.results, result.page_total, result.observed_at
        )
        return FeedAnswer(endpoint, params, fetched)
