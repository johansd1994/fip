import logging
import traceback
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from src.adapters.providers.api_football import (
    ApiFootballClient,
    ApiFootballSeasonFixtures,
    date_params,
    live_params,
    season_params,
)
from src.application.errors import (
    DailyLimitReached,
    ProviderAuthError,
    ProviderConfigError,
    ProviderContractError,
    ProviderError,
    ProviderHTTPError,
    ProviderPlanError,
    ProviderUnavailable,
    QuotaExceeded,
    RateLimited,
)
from src.domain.quota import DenialReason, Purpose, RequestOutcome

KEY = "synthetic-secret-key-123"
NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
BASE_URL = "https://v3.football.api-sports.io"


class FakeLedger:
    def __init__(self, budget: int = 100) -> None:
        self.budget = budget
        self.reserved: list[str] = []
        self.purposes: list[Purpose] = []
        self.completed: list[dict] = []

    def reserve(self, endpoint, purpose=Purpose.GENERAL):
        if len(self.reserved) >= self.budget:
            raise QuotaExceeded(DenialReason.DAILY_BUDGET, None)
        self.reserved.append(endpoint)
        self.purposes.append(purpose)
        return uuid4()

    def complete(
        self,
        reservation_id,
        outcome,
        http_status=None,
        daily_remaining=None,
        minute_remaining=None,
        blocked_until=None,
    ):
        self.completed.append(
            {
                "outcome": outcome,
                "http_status": http_status,
                "daily_remaining": daily_remaining,
                "minute_remaining": minute_remaining,
                "blocked_until": blocked_until,
            }
        )


def envelope(response=None, *, errors=None, current=1, total=1):
    response = [{"synthetic": True}] if response is None else response
    return {
        "errors": [] if errors is None else errors,
        "results": len(response),
        "paging": {"current": current, "total": total},
        "response": response,
    }


def make(*replies, budget=100, sleeps=None, **overrides):
    """Build a client over a mock transport replaying replies in order."""
    ledger = FakeLedger(budget)
    requests: list[httpx.Request] = []
    queue = list(replies)

    def handler(request):
        requests.append(request)
        reply = queue.pop(0)
        if isinstance(reply, type) and issubclass(reply, Exception):
            raise reply(f"synthetic failure {KEY}", request=request)
        return reply

    options = {
        "base_url": BASE_URL,
        "api_key": SecretStr(KEY),
        "enabled": True,
        "ledger": ledger,
        "transport": httpx.MockTransport(handler),
        "sleep": (sleeps if sleeps is not None else []).append,
        "clock": lambda: NOW,
        "jitter": lambda: 0.0,
    }
    options.update(overrides)
    return ApiFootballClient(**options), ledger, requests


def ok(payload=None, headers=None, status=200):
    payload = envelope() if payload is None else payload
    return httpx.Response(status, json=payload, headers=headers)


def assert_no_key(error: BaseException):
    text = "".join(traceback.format_exception(error)) + repr(error)
    assert KEY not in text
    assert error.__cause__ is None and error.__context__ is None


def test_success_reserves_sends_key_and_records_headers():
    headers = {"x-ratelimit-requests-remaining": "77", "x-ratelimit-remaining": "9"}
    client, ledger, requests = make(ok(headers=headers))
    result = client.get("fixtures", {"league": 1})
    assert result.response == [{"synthetic": True}]
    assert (result.results, result.page_current, result.page_total) == (1, 1, 1)
    assert result.observed_at == NOW
    assert requests[0].headers["x-apisports-key"] == KEY
    assert str(requests[0].url) == f"{BASE_URL}/fixtures?league=1"
    assert ledger.reserved == ["fixtures"]
    assert ledger.completed == [
        {
            "outcome": RequestOutcome.SUCCESS,
            "http_status": 200,
            "daily_remaining": 77,
            "minute_remaining": 9,
            "blocked_until": None,
        }
    ]


@pytest.mark.parametrize("value", ["-1", "abc", "1.5", "", "9" * 30])
def test_invalid_remaining_headers_are_ignored(value):
    headers = {"x-ratelimit-requests-remaining": value, "x-ratelimit-remaining": value}
    client, ledger, _ = make(ok(headers=headers))
    client.get("status")
    assert ledger.completed[0]["daily_remaining"] is None
    assert ledger.completed[0]["minute_remaining"] is None


def test_empty_response_is_valid():
    client, ledger, _ = make(ok(envelope([])))
    assert client.get("injuries").response == []
    assert ledger.completed[0]["outcome"] is RequestOutcome.SUCCESS


def test_status_response_object_is_valid():
    payload = envelope() | {"response": {"account": "synthetic"}, "results": 1}
    client, _, _ = make(ok(payload))
    assert client.get("status").response == {"account": "synthetic"}


@pytest.mark.parametrize(
    "errors,error_type,outcome,blocked",
    [
        (
            {"requests": "x"},
            DailyLimitReached,
            RequestOutcome.QUOTA_EXHAUSTED,
            timedelta(hours=24),
        ),
        (
            {"rateLimit": "x"},
            RateLimited,
            RequestOutcome.RATE_LIMITED,
            timedelta(seconds=60),
        ),
        ({"token": "x"}, ProviderAuthError, RequestOutcome.AUTH_ERROR, None),
        ({"season": KEY}, ProviderError, RequestOutcome.PROVIDER_ERROR, None),
        ([KEY], ProviderError, RequestOutcome.PROVIDER_ERROR, None),
    ],
)
def test_envelope_errors(errors, error_type, outcome, blocked):
    client, ledger, requests = make(ok(envelope([], errors=errors)))
    with pytest.raises(error_type) as caught:
        client.get("fixtures")
    assert_no_key(caught.value)
    assert len(requests) == 1
    assert ledger.completed[0]["outcome"] is outcome
    expected = NOW + blocked if blocked else None
    assert ledger.completed[0]["blocked_until"] == expected


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"errors": []}),
        httpx.Response(
            200, json={k: v for k, v in envelope().items() if k != "errors"}
        ),
        httpx.Response(200, json=envelope() | {"paging": {"current": "1"}}),
        httpx.Response(200, json=envelope() | {"response": None}),
    ],
)
def test_contract_errors(reply):
    client, ledger, _ = make(reply)
    with pytest.raises(ProviderContractError) as caught:
        client.get("teams")
    assert_no_key(caught.value)
    assert ledger.completed[0]["outcome"] is RequestOutcome.CONTRACT_ERROR


@pytest.mark.parametrize(
    "status,error_type,outcome",
    [
        (401, ProviderAuthError, RequestOutcome.AUTH_ERROR),
        (403, ProviderAuthError, RequestOutcome.AUTH_ERROR),
        (404, ProviderHTTPError, RequestOutcome.HTTP_ERROR),
        (302, ProviderHTTPError, RequestOutcome.HTTP_ERROR),
    ],
)
def test_client_errors_are_not_retried(status, error_type, outcome):
    reply = httpx.Response(status, headers={"location": "https://evil.example"})
    client, ledger, requests = make(reply)
    with pytest.raises(error_type) as caught:
        client.get("players")
    assert_no_key(caught.value)
    assert len(requests) == len(ledger.reserved) == 1
    assert ledger.completed[0]["outcome"] is outcome
    assert ledger.completed[0]["http_status"] == status


@pytest.mark.parametrize(
    "retry_after,seconds",
    [
        ("120", 120),
        ("0", 0),
        ("Sat, 10 Jan 2026 12:05:00 GMT", 300),
        (None, 60),
        ("soon", 60),
        ("-5", 60),
    ],
)
def test_429_blocks_without_retry(retry_after, seconds):
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    client, ledger, requests = make(httpx.Response(429, headers=headers))
    with pytest.raises(RateLimited) as caught:
        client.get("standings")
    assert_no_key(caught.value)
    assert len(requests) == 1
    assert caught.value.retry_at == NOW + timedelta(seconds=seconds)
    assert ledger.completed[0]["blocked_until"] == caught.value.retry_at
    assert ledger.completed[0]["outcome"] is RequestOutcome.RATE_LIMITED


def test_absurd_retry_after_does_not_overflow():
    client, ledger, _ = make(httpx.Response(429, headers={"Retry-After": "9" * 40}))
    with pytest.raises(RateLimited):
        client.get("status")
    assert ledger.completed[0]["blocked_until"] == NOW + timedelta(hours=24)


@pytest.mark.parametrize(
    "retry_after,expected",
    [
        ("9" * 5000, timedelta(hours=24)),
        ("86401", timedelta(hours=24)),
        ("0" * 5000 + "120", timedelta(seconds=120)),
        ("Fri, 01 Jan 2100 00:00:00 GMT", timedelta(hours=24)),
        ("Fri, 31 Dec 9999 23:59:59 -2300", timedelta(hours=24)),
        ("Mon, 01 Jan 0001 00:00:00 +2300", timedelta(0)),
        ("Sat, 10 Jan 2026 12:05:00 +9999999", timedelta(seconds=60)),
        ("Sat, 10 Jan " + "9" * 5000 + " 12:05:00 GMT", timedelta(seconds=60)),
    ],
)
def test_hostile_retry_after_is_bounded_and_completed(retry_after, expected):
    client, ledger, _ = make(httpx.Response(429, headers={"Retry-After": retry_after}))
    with pytest.raises(RateLimited) as caught:
        client.get("status")
    assert caught.value.retry_at == NOW + expected
    assert ledger.completed[0]["blocked_until"] == NOW + expected


@pytest.mark.parametrize("value,expected", [("9" * 5000, None), ("0" * 5000 + "7", 7)])
def test_oversized_remaining_headers_still_complete_with_the_block(value, expected):
    headers = {
        "Retry-After": "120",
        "x-ratelimit-requests-remaining": value,
        "x-ratelimit-remaining": value,
    }
    client, ledger, _ = make(httpx.Response(429, headers=headers))
    with pytest.raises(RateLimited):
        client.get("status")
    assert ledger.completed[0]["daily_remaining"] == expected
    assert ledger.completed[0]["minute_remaining"] == expected
    assert ledger.completed[0]["blocked_until"] == NOW + timedelta(seconds=120)


@pytest.mark.parametrize(
    "failure,outcome",
    [
        (httpx.Response(503), RequestOutcome.HTTP_ERROR),
        (httpx.ReadTimeout, RequestOutcome.TIMEOUT),
        (httpx.ConnectError, RequestOutcome.TRANSPORT_ERROR),
    ],
)
def test_transient_failure_then_success_reserves_each_attempt(failure, outcome):
    sleeps: list[float] = []
    client, ledger, _ = make(failure, ok(), sleeps=sleeps)
    assert client.get("fixtures").results == 1
    assert len(ledger.reserved) == 2
    assert [c["outcome"] for c in ledger.completed] == [
        outcome,
        RequestOutcome.SUCCESS,
    ]
    assert sleeps == [1.0]


@pytest.mark.parametrize(
    "failure,error_type",
    [
        (httpx.ReadTimeout, ProviderUnavailable),
        (httpx.LocalProtocolError, ProviderUnavailable),
        (httpx.Response(500), ProviderHTTPError),
    ],
)
def test_retries_are_bounded_with_exponential_backoff(failure, error_type):
    sleeps: list[float] = []
    client, ledger, requests = make(failure, failure, failure, sleeps=sleeps)
    with pytest.raises(error_type) as caught:
        client.get("fixtures")
    assert_no_key(caught.value)
    assert len(requests) == len(ledger.reserved) == 3
    assert sleeps == [1.0, 2.0]


def test_retry_denied_by_budget_stops():
    client, ledger, requests = make(httpx.ReadTimeout, budget=1)
    with pytest.raises(QuotaExceeded) as caught:
        client.get("fixtures")
    assert_no_key(caught.value)
    assert len(requests) == 1 and len(ledger.completed) == 1


def test_decoding_error_is_a_contract_error_without_retry():
    client, ledger, requests = make(httpx.DecodingError)
    with pytest.raises(ProviderContractError) as caught:
        client.get("fixtures")
    assert_no_key(caught.value)
    assert len(requests) == 1
    assert ledger.completed[0]["outcome"] is RequestOutcome.CONTRACT_ERROR


def test_pagination_reserves_every_page():
    client, ledger, requests = make(
        ok(envelope(current=1, total=3)),
        ok(envelope(current=2, total=3)),
        ok(envelope(current=3, total=3)),
    )
    pages = list(client.get_all_pages("players", {"team": 1}))
    assert [p.page_current for p in pages] == [1, 2, 3]
    assert [r.url.params.get("page") for r in requests] == [None, "2", "3"]
    assert len(ledger.reserved) == 3


def test_pagination_stops_when_page_does_not_advance():
    stuck = envelope(current=1, total=3)
    client, _, requests = make(ok(stuck), ok(stuck))
    with pytest.raises(ProviderContractError):
        list(client.get_all_pages("players"))
    assert len(requests) == 2


@pytest.mark.parametrize(
    "overrides",
    [
        {"enabled": False},
        {"api_key": SecretStr("")},
        {"api_key": SecretStr("  ")},
        {"api_key": SecretStr(f"{KEY}\n")},
        {"api_key": SecretStr(f"{KEY}ñ")},
    ],
)
def test_unusable_configuration_never_reserves(overrides):
    client, ledger, requests = make(**overrides)
    with pytest.raises(ProviderConfigError) as caught:
        client.get("status")
    assert_no_key(caught.value)
    assert ledger.reserved == [] and requests == []


@pytest.mark.parametrize(
    "endpoint", ["odds", "/status", "status?x=1", "https://evil.example"]
)
def test_unknown_endpoint_never_reserves(endpoint):
    client, ledger, _ = make()
    with pytest.raises(ProviderConfigError):
        client.get(endpoint)
    assert ledger.reserved == []


@pytest.mark.parametrize(
    "base_url",
    [
        "http://v3.football.api-sports.io",
        "https://evil.example",
        "https://v3.football.api-sports.io.evil.example",
        "https://v3.football.api-sports.io@evil.example",
        "https://user@v3.football.api-sports.io",
        "https://v3.football.api-sports.io:8443",
        "https://v3.football.api-sports.io/proxy",
    ],
)
def test_wrong_base_url_is_rejected(base_url):
    with pytest.raises(ProviderConfigError):
        make(base_url=base_url)


def test_key_is_absent_from_repr_and_logs(caplog):
    caplog.set_level(logging.DEBUG)
    client, _, _ = make(ok(), httpx.ReadTimeout, httpx.Response(401))
    result = client.get("status")
    with pytest.raises(ProviderAuthError):
        client.get("status")
    assert KEY not in repr(client) + repr(vars(client)) + repr(result) + caplog.text


def test_ledger_failure_prevents_the_request():
    client, ledger, requests = make(ok())

    def broken(endpoint, purpose):
        raise RuntimeError("synthetic ledger outage")

    ledger.reserve = broken
    with pytest.raises(RuntimeError):
        client.get("status")
    assert requests == []


def test_plan_error_is_specific_and_does_not_block():
    client, ledger, requests = make(ok(envelope([], errors={"plan": KEY})))
    with pytest.raises(ProviderPlanError) as caught:
        client.get("fixtures")
    assert_no_key(caught.value)
    assert len(requests) == 1
    assert ledger.completed[0]["outcome"] is RequestOutcome.PROVIDER_ERROR
    assert ledger.completed[0]["blocked_until"] is None


def test_season_fixtures_adapter_requests_league_and_season():
    client, _, requests = make(ok())
    provider = ApiFootballSeasonFixtures(client)
    result = provider.fetch(season_params("premier_league", 2024))
    assert str(requests[0].url) == f"{BASE_URL}/fixtures?league=39&season=2024"
    assert (provider.name, provider.endpoint) == ("api_football", "fixtures")
    assert (result.results, result.page_total, result.observed_at) == (1, 1, NOW)


def test_every_attempt_carries_the_purpose_retries_included():
    client, ledger, _ = make(ok(status=500), ok())
    client.get("fixtures/live", live_params(), purpose=Purpose.LIVE)
    assert ledger.purposes == [Purpose.LIVE, Purpose.LIVE]


def test_the_purpose_is_general_by_default():
    client, ledger, _ = make(ok())
    client.get("status")
    assert ledger.purposes == [Purpose.GENERAL]


@pytest.mark.parametrize(
    "endpoint,params,query",
    [
        ("fixtures/live", live_params(), "live=all"),
        ("fixtures/live", live_params((39, 140)), "live=39-140"),
        ("fixtures/date", date_params(date(2027, 1, 2)), "date=2027-01-02"),
    ],
)
def test_logical_endpoints_are_the_fixtures_path(endpoint, params, query):
    client, ledger, requests = make(ok())
    client.get(endpoint, params)
    assert str(requests[0].url) == f"{BASE_URL}/fixtures?{query}"
    assert ledger.reserved == [endpoint]


@pytest.mark.parametrize(
    "endpoint,params",
    [
        ("fixtures/live", None),
        ("fixtures/live", {"date": "2027-01-02"}),
        ("fixtures/live", {"live": "all", "league": 39}),
        ("fixtures/live", {"live": "39,140"}),
        ("fixtures/live", {"live": 39}),
        ("fixtures/date", None),
        ("fixtures/date", {"live": "all"}),
        ("fixtures/date", {"date": "2027-1-2"}),
        ("fixtures/date", {"date": "2027-02-30"}),
        ("fixtures/date", {"date": "2027-01-02", "league": 39}),
    ],
)
def test_logical_endpoints_accept_only_their_parameter(endpoint, params):
    client, ledger, requests = make()
    with pytest.raises(ProviderConfigError):
        client.get(endpoint, params)
    assert ledger.reserved == [] and requests == []
