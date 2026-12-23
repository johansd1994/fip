"""Season ingestion use case over fakes. All data is synthetic."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from src.application.errors import (
    DailyLimitReached,
    ProviderPlanError,
    ProviderUnavailable,
    QuotaExceeded,
    RateLimited,
)
from src.application.ingest_seasons import (
    IngestSeasons,
    import_seasons,
    plan_pending,
)
from src.application.ports import (
    FetchedPayload,
    LocalSeasonFile,
    PayloadSource,
    RunState,
)
from src.domain.quota import DenialReason

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
IDS = {"alpha": 1, "beta": 2}


def params_for(competition, season):
    return {"league": IDS[competition], "season": season}


def row(league, season, fixture):
    return {
        "fixture": {"id": fixture},
        "league": {"id": league, "season": season},
    }


def fetched(params, rows=None, **overrides):
    rows = (
        [row(params["league"], params["season"], n) for n in (1, 2)]
        if rows is None
        else rows
    )
    values = {
        "response": rows,
        "results": len(rows),
        "page_total": 1,
        "observed_at": NOW,
    }
    return FetchedPayload(**(values | overrides))


class FakeStore:
    def __init__(self, stored=()):
        self.stored = list(stored)
        self.saved = []
        self.runs = []
        self.finished = []

    def start_run(self, provider, command):
        self.runs.append((provider, command))
        return uuid4()

    def finish_run(self, run_id, state, request_count, stored_count, error_code=None):
        self.finished.append((state, request_count, stored_count, error_code))

    def stored_params(self, provider, endpoint):
        return self.stored

    def save(self, run_id, payload):
        new = all(
            (p.params, p.response) != (payload.params, payload.response)
            for p in self.saved
        )
        if new:
            self.saved.append(payload)
        return new


class FakeProvider:
    name = "synthetic"
    endpoint = "fixtures"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def fetch(self, params):
        self.calls.append(dict(params))
        reply = self.replies.pop(0) if self.replies else None
        if isinstance(reply, Exception):
            raise reply
        return fetched(params) if reply is None else reply


class Clock:
    def __init__(self):
        self.now = NOW
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += timedelta(seconds=seconds)


def pending(seasons=(2022, 2023), stored=()):
    return plan_pending(["alpha", "beta"], seasons, params_for, stored)


def execute(*replies, seasons=(2022, 2023)):
    store, provider, clock = FakeStore(), FakeProvider(*replies), Clock()
    use_case = IngestSeasons(store, provider, sleep=clock.sleep, clock=clock)
    report = use_case.execute(pending(seasons), "seasons --execute")
    return report, store, provider, clock


def keys(requests):
    return [(r.competition, r.season) for r in requests]


def test_plan_is_newest_season_first_then_configured_order():
    assert keys(pending()) == [
        ("alpha", 2023),
        ("beta", 2023),
        ("alpha", 2022),
        ("beta", 2022),
    ]


def test_plan_skips_what_is_already_stored():
    stored = [{"season": 2023, "league": 1}, {"league": 2, "season": 2022}]
    assert keys(pending(stored=stored)) == [("beta", 2023), ("alpha", 2022)]


def test_success_stores_every_season_as_api_source():
    report, store, provider, _ = execute()
    assert report.state is RunState.SUCCEEDED
    assert (report.request_count, report.stored_count, report.pending) == (4, 4, ())
    assert len(provider.calls) == 4
    assert store.runs == [("synthetic", "seasons --execute")]
    assert store.finished == [(RunState.SUCCEEDED, 4, 4, None)]
    assert {p.source for p in store.saved} == {PayloadSource.API}
    assert store.saved[0].params == {"league": 1, "season": 2023}


GOOD = {"league": 1, "season": 2023}


@pytest.mark.parametrize(
    "bad",
    [
        fetched(GOOD, page_total=2),
        fetched(GOOD, results=3),
        fetched(GOOD, rows=[]),
        fetched(GOOD, rows=[row(9, 2023, 1)]),
        fetched(GOOD, rows=[row(1, 1999, 1)]),
        fetched(GOOD, rows=[row(1, 2023, 1), row(1, 2023, 1)]),
        fetched(GOOD, rows=[row(1, 2023, None)]),
        fetched(GOOD, rows=[row(True, 2023, 1)]),
        fetched(GOOD, rows=["synthetic"]),
        fetched(GOOD, rows=[{"league": None, "fixture": {"id": 1}}]),
        fetched(GOOD, response={"synthetic": True}, results=1),
    ],
    ids=[
        "paginated",
        "count",
        "empty",
        "league",
        "season",
        "duplicate",
        "no-id",
        "bool-league",
        "not-a-row",
        "no-league",
        "not-a-list",
    ],
)
def test_invalid_season_is_a_contract_error_and_stores_nothing(bad):
    report, store, _, _ = execute(bad)
    assert report.state is RunState.FAILED
    assert report.error_code == "ProviderContractError"
    assert store.saved == []
    assert store.finished == [(RunState.FAILED, 1, 0, "ProviderContractError")]


@pytest.mark.parametrize(
    "reason",
    [DenialReason.PER_MINUTE_BUDGET, DenialReason.PROVIDER_MINUTE_REMAINING],
)
def test_minute_denial_waits_until_retry_at_and_continues(reason):
    denial = QuotaExceeded(reason, NOW + timedelta(seconds=30))
    report, _, provider, clock = execute(denial)
    assert report.state is RunState.SUCCEEDED
    assert clock.sleeps == [31.0]  # one second of margin over retry_at
    assert len(provider.calls) == 5
    assert report.request_count == 4  # a refused fetch sent nothing


def test_minute_waits_are_bounded():
    denial = QuotaExceeded(DenialReason.PER_MINUTE_BUDGET, NOW)
    report, _, _, clock = execute(*[denial] * 50)
    assert report.state is RunState.STOPPED
    assert len(clock.sleeps) == 5


@pytest.mark.parametrize(
    "error",
    [
        QuotaExceeded(DenialReason.DAILY_BUDGET, NOW + timedelta(hours=1)),
        QuotaExceeded(DenialReason.PROVIDER_REMAINING, NOW + timedelta(hours=1)),
        QuotaExceeded(DenialReason.BLOCKED, NOW + timedelta(hours=1)),
        RateLimited(NOW + timedelta(hours=1)),
        DailyLimitReached(NOW + timedelta(hours=1)),
    ],
)
def test_other_quota_reasons_stop_cleanly(error):
    report, store, _, clock = execute(None, error)
    assert report.state is RunState.STOPPED
    assert report.retry_at == NOW + timedelta(hours=1)
    assert clock.sleeps == []
    assert keys(report.pending) == [("beta", 2023), ("alpha", 2022), ("beta", 2022)]
    assert len(store.saved) == 1
    assert store.finished[0][0] is RunState.STOPPED
    assert store.finished[0][3] is None


def test_zero_minute_budget_stops_instead_of_waiting():
    report, *_ = execute(QuotaExceeded(DenialReason.PER_MINUTE_BUDGET, None))
    assert (report.state, report.retry_at) == (RunState.STOPPED, None)


@pytest.mark.parametrize(
    "error",
    [
        ProviderPlanError("synthetic"),
        ProviderUnavailable("synthetic"),
        RuntimeError("secret"),
    ],
)
def test_other_errors_fail_with_the_class_name_only(error):
    report, store, _, _ = execute(error)
    name = type(error).__name__
    assert (report.state, report.error_code) == (RunState.FAILED, name)
    assert store.finished == [(RunState.FAILED, 1, 0, name)]


def test_import_keeps_observed_at_and_skips_invalid_files():
    earlier = NOW - timedelta(days=3)
    files = [
        LocalSeasonFile("good", GOOD, fetched(GOOD, observed_at=earlier)),
        LocalSeasonFile("unreadable", GOOD, None),
        LocalSeasonFile("wrong", GOOD, fetched(GOOD, rows=[])),
    ]
    store = FakeStore()
    report = import_seasons(store, "synthetic", "fixtures", files, "import-local")
    assert report.invalid == ("unreadable", "wrong")
    assert (report.stored_count, report.duplicate_count) == (1, 0)
    assert store.saved[0].observed_at == earlier
    assert store.saved[0].source is PayloadSource.LOCAL_IMPORT
    assert store.finished == [(RunState.FAILED, 0, 1, "ProviderContractError")]


def test_import_reports_identical_content_as_a_duplicate():
    file = LocalSeasonFile("good", GOOD, fetched(GOOD))
    store = FakeStore()
    report = import_seasons(store, "synthetic", "fixtures", [file, file], "x")
    assert (report.stored_count, report.duplicate_count, report.invalid) == (1, 1, ())
    assert store.finished == [(RunState.SUCCEEDED, 0, 1, None)]
