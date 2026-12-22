"""API-Football v3 client. Every HTTP attempt is reserved in the quota ledger."""

import random
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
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
    ProviderUnavailable,
    RateLimited,
)
from src.application.ports import QuotaLedgerPort
from src.domain.quota import RequestOutcome

API_HOST = "v3.football.api-sports.io"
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
    }
)
_DEFAULT_RETRY_AFTER = 60
_MAX_RETRY_AFTER = 365 * 24 * 3600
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


def _remaining(value: str | None) -> int | None:
    if value is None or not value.isascii() or not value.isdigit():
        return None
    number = int(value)
    return number if number <= _MAX_INT else None


def _retry_at(value: str | None, now: datetime) -> datetime:
    value = (value or "").strip()
    if value.isascii() and value.isdigit():
        return now + timedelta(seconds=min(int(value), _MAX_RETRY_AFTER))
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return now + timedelta(seconds=_DEFAULT_RETRY_AFTER)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return max(now, parsed.astimezone(UTC))


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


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

    def get(self, endpoint: str, params: Params | None = None) -> ProviderResponse:
        self._check_usable(endpoint)
        retry = 0
        while True:
            result = self._attempt(endpoint, params)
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
        self, endpoint: str, params: Params | None = None
    ) -> Iterator[ProviderResponse]:
        query = dict(params or {})
        query.pop("page", None)  # some endpoints reject an explicit first page
        page = 1
        while True:
            result = self.get(endpoint, query)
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
        self, endpoint: str, params: Params | None
    ) -> ProviderResponse | _Failure:
        """Run one reserved attempt."""
        reservation = self._ledger.reserve(endpoint)
        response: httpx.Response | RequestOutcome
        try:
            response = self._http.get(
                endpoint,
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
