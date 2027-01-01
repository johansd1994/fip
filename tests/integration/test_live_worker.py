"""The live worker and its adapters on a test database. Synthetic data only."""

from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import event, text

from src.adapters.db.live_schedule import PostgresLiveSchedule
from src.adapters.db.live_store import LIVE_LOCK_KEY, PostgresLiveStore
from src.adapters.db.quota_ledger import PostgresQuotaLedger
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.worker_lock import WORKER_LOCK_KEY, PostgresWorkerLock
from src.adapters.providers.api_football_fixtures import ApiFootballDateFixtureParser
from src.application.live_worker import WorkerState, WorkerStatus
from src.application.ports import LiveSighting
from src.config.settings import Settings
from src.domain.live_plan import DateHistory, WatchedMatch
from src.domain.quota import Purpose, QuotaPolicy, RequestOutcome
from src.pipelines.live import cli
from tests.fixture_rows import fixture_row
from tests.integration.test_live_store import (
    count,
    engine,  # noqa: F401
    publish,
    rows,
    save,
    see,
)
from tests.integration.test_quota_ledger import database  # noqa: F401
from tests.integration.test_silver_store import NOW
from tests.live_rows import live_row

pytestmark = pytest.mark.integration

PROVIDER = "api_football"
# The calendar fixture knows matches 1000 and 1001, kicking off on this day.
KICKOFF = NOW + timedelta(hours=2)
DAY = KICKOFF.date()


class Clock:
    """Sleeping moves it; a hook may act while the worker sleeps."""

    def __init__(self, now):
        self.now, self.slept, self.hook = now, [], None

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        assert seconds > 0, "a tight loop"
        self.slept.append(seconds)
        self.now += timedelta(seconds=seconds)
        if self.hook:
            self.hook()


class Provider:
    """A mock transport: one reply per path query, counted."""

    def __init__(self, live=None, date=None):
        self.requests: list[str] = []
        self.live = live or (lambda: [live_row(events=None)])
        self.date = date or (lambda: [day_row(1000, 1), day_row(1001, 3)])

    def __call__(self, request):
        query = request.url.query.decode()
        self.requests.append(query)
        reply = self.live() if query.startswith("live") else self.date()
        if isinstance(reply, httpx.Response):
            return reply
        return httpx.Response(
            200,
            json={
                "errors": [],
                "results": len(reply),
                "paging": {"current": 1, "total": 1},
                "response": reply,
            },
        )

    @property
    def live_requests(self):
        return [q for q in self.requests if q.startswith("live")]


def day_row(fixture_id, home, status="NS", goals=(None, None)):
    return fixture_row(
        fixture_id,
        home=home,
        away=home + 1,
        status=status,
        fulltime=goals,
        season=2026,
        kickoff=KICKOFF.isoformat(),
    )


def settings_for(engine, **changes):  # noqa: F811
    return Settings(
        _env_file=None,
        database_url=engine.url.render_as_string(hide_password=False),
        live_enabled=True,
        api_football_enabled=True,
        api_football_key="synthetic",
        **changes,
    )


def work(engine, provider, clock, until, **changes):  # noqa: F811
    return cli.main(
        ["run"],
        settings=settings_for(engine, **changes),
        transport=httpx.MockTransport(provider),
        clock=clock,
        sleep=clock.sleep,
        until=until,
    )


def worker_row(engine):  # noqa: F811
    [row] = rows(engine, "SELECT * FROM metadata.live_worker")
    return row


@pytest.fixture
def clean(engine):  # noqa: F811
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE metadata.quota_ledger"))
    return engine


@pytest.fixture
def calendar(clean):
    """Two matches already in silver, learnt the day before."""
    day = [day_row(1000, 1), day_row(1001, 3)]
    yesterday = {"date": str((KICKOFF - timedelta(days=1)).date())}
    save(clean, "fixtures/date", yesterday, day, KICKOFF - timedelta(days=1))
    publish(clean, ApiFootballDateFixtureParser())
    return clean


def ledger(engine, clock):  # noqa: F811
    return PostgresQuotaLedger(engine, QuotaPolicy(), PROVIDER, "default", clock)


def test_the_usage_is_read_without_reserving(clean):
    clock = Clock(KICKOFF)
    subject = ledger(clean, clock)
    reservation = subject.reserve("fixtures/live", purpose=Purpose.LIVE)
    subject.complete(
        reservation,
        RequestOutcome.RATE_LIMITED,
        blocked_until=KICKOFF + timedelta(minutes=10),
    )
    found = subject.usage()
    assert [(a.attempted_at, a.purpose) for a in found.attempts] == [
        (KICKOFF, Purpose.LIVE)
    ]
    assert found.blocked_until == KICKOFF + timedelta(minutes=10)
    assert count(clean, "metadata.quota_ledger") == 1


def test_the_schedule_prefers_the_latest_word_about_a_match(calendar):  # noqa: F811
    schedule = PostgresLiveSchedule(calendar, PROVIDER)
    window = KICKOFF - timedelta(days=1), KICKOFF + timedelta(days=1)
    assert schedule.matches(*window) == [WatchedMatch(KICKOFF, "NS")] * 2
    see(calendar, 220, live_row(status="FT", elapsed=90))
    found = sorted(schedule.matches(*window), key=lambda m: m.status)
    seen = NOW + timedelta(minutes=220)
    assert found == [
        WatchedMatch(KICKOFF, "FT", finished_at=seen),
        WatchedMatch(KICKOFF, "NS"),
    ]
    assert schedule.matches(KICKOFF + timedelta(days=1), window[1]) == []


def test_the_history_counts_answers_and_failed_runs(clean):
    for at in (KICKOFF, KICKOFF + timedelta(hours=4)):  # the same content twice
        save(clean, "fixtures/date", {"date": "2026-01-10"}, [], at)
    store = PostgresRawPayloadStore(clean, lambda: KICKOFF)
    from src.application.ports import RunState

    for state in (RunState.FAILED, RunState.STOPPED, RunState.SUCCEEDED):
        run_id = store.start_run(PROVIDER, "live date 2026-01-11")
        store.finish_run(run_id, state, 1, 0)
    found = PostgresLiveSchedule(clean, PROVIDER).history(
        [DAY, date(2026, 1, 11), date(2026, 1, 12)]
    )
    assert found[DAY] == DateHistory((KICKOFF, KICKOFF + timedelta(hours=4)))
    assert found[date(2026, 1, 11)] == DateHistory(failures=(KICKOFF,))
    assert date(2026, 1, 12) not in found


def test_the_heartbeat_is_one_row(clean):
    schedule = PostgresLiveSchedule(clean, PROVIDER)
    schedule.report(WorkerStatus(KICKOFF, WorkerState.ACTIVE))
    later = KICKOFF + timedelta(minutes=1)
    schedule.report(
        WorkerStatus(
            later, WorkerState.PAUSED, timedelta(minutes=5), later, "TimeoutException"
        )
    )
    row = worker_row(clean)
    assert (row["heartbeat_at"], row["state"]) == (later, "paused")
    assert (row["interval_seconds"], row["next_poll_at"]) == (300, later)
    assert row["error_code"] == "TimeoutException"


def test_the_session_lock_admits_one_holder_and_blocks_no_writer(
    calendar,  # noqa: F811
):
    assert WORKER_LOCK_KEY != LIVE_LOCK_KEY
    first, second = PostgresWorkerLock(calendar), PostgresWorkerLock(calendar)
    try:
        assert first.acquire() and first.held()
        assert not second.acquire()
        see(calendar, 1, live_row())  # the store takes its own lock and ends
        assert count(calendar, "silver.live_states") == 1
        first.release()
        assert not first.held()
        assert second.acquire()
    finally:
        first.release()
        second.release()


def kill_lock_holders(engine):  # noqa: F811
    with engine.begin() as connection:
        connection.execute(
            text(
                "SELECT pg_terminate_backend(pid, 5000) FROM pg_locks "
                "WHERE locktype = 'advisory' AND granted "
                # pg_locks shows the whole server: never a worker of another base.
                "AND database = (SELECT oid FROM pg_database "
                "WHERE datname = current_database()) "
                "AND ((classid::bigint << 32) | objid::bigint) = :key"
            ),
            {"key": WORKER_LOCK_KEY},
        )


def test_a_killed_lock_connection_frees_the_lock(clean):
    first, second = PostgresWorkerLock(clean), PostgresWorkerLock(clean)
    try:
        assert first.acquire()
        kill_lock_holders(clean)
        assert not first.held()
        assert second.acquire()
        assert not first.held()
    finally:
        first.release()
        second.release()


def test_release_unlocks_before_it_drops_the_connection(clean):
    """Closing alone returns before PostgreSQL has freed the lock."""
    lock = PostgresWorkerLock(clean)
    assert lock.acquire()
    done = []

    def statement(connection, cursor, sql, *args):
        done.append("unlock" if "pg_advisory_unlock" in sql else "other")

    def invalidated(*args):
        done.append("invalidate")

    event.listen(clean, "before_cursor_execute", statement)
    event.listen(clean, "invalidate", invalidated)
    try:
        lock.release()
    finally:
        event.remove(clean, "before_cursor_execute", statement)
        event.remove(clean, "invalidate", invalidated)
    assert done == ["unlock", "invalidate"]


def test_releasing_a_lost_connection_raises_nothing(clean):
    lock = PostgresWorkerLock(clean)
    assert lock.acquire()
    kill_lock_holders(clean)
    lock.release()
    assert not lock.held()


def test_a_second_worker_exits_and_asks_for_nothing(calendar, capsys):  # noqa: F811
    holder = PostgresWorkerLock(calendar)
    provider, clock = Provider(), Clock(KICKOFF)
    try:
        assert holder.acquire()
        code = work(calendar, provider, clock, KICKOFF + timedelta(hours=1))
    finally:
        holder.release()
    assert code != 0 and provider.requests == []
    assert "Ya hay un worker en vivo" in capsys.readouterr().err
    assert count(calendar, "metadata.live_worker") == 0


def test_a_disabled_worker_says_so(clean, capsys):
    settings = settings_for(clean).model_copy(update={"live_enabled": False})
    assert cli.main(["run"], settings=settings) != 0
    assert "LIVE_ENABLED=true" in capsys.readouterr().err
    assert Settings(_env_file=None).live_enabled is False


def test_a_worker_that_lost_its_lock_stops_before_asking_again(
    calendar,  # noqa: F811
):
    provider, clock = Provider(), Clock(KICKOFF + timedelta(minutes=10))
    asked = []

    def kill_after_the_first_poll():
        if provider.live_requests and not asked:
            asked.extend(provider.requests)
            kill_lock_holders(calendar)

    clock.hook = kill_after_the_first_poll
    code = work(calendar, provider, clock, clock.now + timedelta(hours=2))
    assert code != 0
    assert asked and provider.requests == asked


def test_a_cycle_stores_and_reports(calendar):  # noqa: F811
    provider, clock = Provider(), Clock(KICKOFF + timedelta(minutes=10))
    assert work(calendar, provider, clock, clock.now + timedelta(minutes=20)) == 0
    assert provider.requests[0] == "date=2026-01-10"
    assert len(provider.live_requests) >= 1
    assert count(calendar, "silver.live_states") == 1
    runs = rows(
        calendar,
        "SELECT command, state, request_count FROM metadata.ingestion_runs "
        "WHERE command LIKE 'live %' AND command <> 'live transform'",
    )
    assert {r["command"] for r in runs} == {"live date 2026-01-10", "live poll"}
    assert {(r["state"], r["request_count"]) for r in runs} == {("succeeded", 1)}
    purposes = rows(calendar, "SELECT DISTINCT purpose FROM metadata.quota_ledger")
    assert {p["purpose"] for p in purposes} == {"live", "general"}
    row = worker_row(calendar)
    assert (row["state"], row["error_code"]) == ("stopped", None)


def test_an_unknown_fixture_does_not_bring_the_calendar_again(
    calendar,  # noqa: F811
):
    provider = Provider(live=lambda: [live_row(7777, home=70, away=71)])
    clock = Clock(KICKOFF + timedelta(minutes=10))
    work(calendar, provider, clock, clock.now + timedelta(hours=1))
    assert len(provider.live_requests) > 3
    assert len(provider.requests) - len(provider.live_requests) == 1


def test_the_heartbeat_advances_during_a_long_wait(clean):
    provider = Provider(date=lambda: [])
    clock = Clock(KICKOFF)
    beats = []
    clock.hook = lambda: beats.append(
        (worker_row(clean)["heartbeat_at"], worker_row(clean)["state"])
    )
    work(clean, provider, clock, KICKOFF + timedelta(minutes=10))
    assert provider.requests == ["date=2026-01-10"]
    assert len({at for at, _ in beats}) >= 19
    assert {state for _, state in beats} == {"paused"}
    assert max(clock.slept) <= 30


def test_a_rate_limit_waits_until_it_ends(calendar):  # noqa: F811
    replies = [httpx.Response(429, headers={"retry-after": "1800"})]
    provider = Provider(live=lambda: replies.pop() if replies else [live_row()])
    clock = Clock(KICKOFF + timedelta(minutes=10))
    times = []
    provider_live = provider.live

    def live():
        times.append(clock.now)
        return provider_live()

    provider.live = live
    work(calendar, provider, clock, clock.now + timedelta(hours=1))
    assert times[1] - times[0] >= timedelta(minutes=30)
    assert len(times) >= 2
    states = rows(
        calendar,
        "SELECT state, error_code FROM metadata.ingestion_runs "
        "WHERE command = 'live poll' ORDER BY started_at LIMIT 1",
    )
    assert states[0]["state"] == "stopped"


def timeout():
    raise httpx.ReadTimeout("synthetic")


@pytest.mark.parametrize(
    "reply,code",
    [
        (timeout, "ProviderUnavailable"),
        (lambda: httpx.Response(503), "ProviderHTTPError"),
        (lambda: httpx.Response(200, json={"nonsense": 1}), "ProviderContractError"),
    ],
)
def test_a_passing_failure_is_recorded_and_survived(
    calendar, reply, code  # noqa: F811
):
    provider = Provider(live=reply)
    clock = Clock(KICKOFF + timedelta(minutes=10))
    codes = []
    clock.hook = lambda: codes.append(worker_row(calendar)["error_code"])
    assert work(calendar, provider, clock, clock.now + timedelta(hours=1)) == 0
    assert code in codes
    # One request per turn, never closer than the minimum interval.
    assert 3 <= len(provider.live_requests) <= 12
    failed = rows(
        calendar,
        "SELECT DISTINCT error_code FROM metadata.ingestion_runs "
        "WHERE state = 'failed'",
    )
    assert [f["error_code"] for f in failed] == [code]


def test_a_failing_date_is_asked_a_bounded_number_of_times(clean):
    provider = Provider(date=lambda: httpx.Response(500))
    clock = Clock(KICKOFF)
    assert work(clean, provider, clock, KICKOFF + timedelta(hours=6)) == 0
    assert provider.requests == ["date=2026-01-10"] * 3


def test_rejected_credentials_stop_the_worker(clean, capsys):
    provider = Provider(date=lambda: httpx.Response(401))
    clock = Clock(KICKOFF)
    assert work(clean, provider, clock, KICKOFF + timedelta(hours=6)) != 0
    assert len(provider.requests) == 1
    row = worker_row(clean)
    assert (row["state"], row["error_code"]) == ("stopped", "ProviderAuthError")
    assert "ProviderAuthError" in capsys.readouterr().err


def test_ctrl_c_records_stopped_and_frees_the_lock(clean):
    clock = Clock(KICKOFF)

    def interrupt():
        raise KeyboardInterrupt

    clock.hook = interrupt
    assert work(clean, Provider(date=lambda: []), clock, None) == 0
    assert worker_row(clean)["state"] == "stopped"
    lock = PostgresWorkerLock(clean)
    try:
        assert lock.acquire()
    finally:
        lock.release()


def test_a_restart_repeats_nothing(calendar):  # noqa: F811
    provider, clock = Provider(), Clock(KICKOFF + timedelta(minutes=10))
    work(calendar, provider, clock, clock.now + timedelta(minutes=2))
    first = list(provider.requests)
    work(calendar, provider, clock, clock.now + timedelta(minutes=1))
    assert provider.requests == first


def test_the_store_and_the_schedule_share_the_bronze_payload(
    calendar,  # noqa: F811
):
    """The worker passes the store what it saved, under the same key."""
    provider, clock = Provider(), Clock(KICKOFF + timedelta(minutes=10))
    work(calendar, provider, clock, clock.now + timedelta(minutes=12))
    assert count(calendar, "silver.live_observations") == len(provider.live_requests)
    assert (
        PostgresLiveStore(calendar)
        .record(LiveSighting(PROVIDER, {"live": "all"}, clock.now, ()))
        .observations
        == 0
    )


def test_a_permanent_database_error_stops_after_one_request(
    calendar, capsys  # noqa: F811
):
    rename = "ALTER TABLE silver.{} RENAME TO {}"
    table, away = "live_observations", "live_observations_away"
    provider, clock = Provider(), Clock(KICKOFF + timedelta(minutes=10))
    with calendar.begin() as connection:
        connection.execute(text(rename.format(table, away)))
    try:
        code = work(calendar, provider, clock, clock.now + timedelta(hours=1))
    finally:
        with calendar.begin() as connection:
            connection.execute(text(rename.format(away, table)))
    assert code != 0 and len(provider.live_requests) == 1
    row = worker_row(calendar)
    assert (row["state"], row["error_code"]) == ("stopped", "ProgrammingError")
    assert "El worker se detuvo: ProgrammingError." in capsys.readouterr().err


def drop_connections(engine):  # noqa: F811
    """Every other session of the database, except the holder of the lock."""
    with engine.begin() as connection:
        connection.execute(
            text(
                "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity "
                "WHERE datname = current_database() AND pid <> pg_backend_pid() "
                "AND pid NOT IN (SELECT pid FROM pg_locks WHERE locktype = "
                "'advisory' AND ((classid::bigint << 32) | objid::bigint) = :key)"
            ),
            {"key": WORKER_LOCK_KEY},
        )


def test_a_dropped_connection_is_survived(calendar):  # noqa: F811
    provider, clock = Provider(), Clock(KICKOFF + timedelta(minutes=10))
    answer = provider.live

    def live():
        if len(provider.live_requests) == 1:
            drop_connections(calendar)
        return answer()

    provider.live = live
    assert work(calendar, provider, clock, clock.now + timedelta(hours=1)) == 0
    calendar.dispose()  # its own pooled connections were dropped too
    assert len(provider.live_requests) > 1
    assert count(calendar, "silver.live_observations") >= 1
    failed = rows(
        calendar,
        "SELECT error_code FROM metadata.ingestion_runs WHERE state = 'failed'",
    )
    assert [f["error_code"] for f in failed] == ["OperationalError"]
