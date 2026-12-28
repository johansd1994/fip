"""PostgreSQL ledger tests. All rows are synthetic and live in a _test database."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from src.adapters.db.quota_ledger import PostgresQuotaLedger
from src.application.errors import QuotaExceeded
from src.config.settings import ROOT, get_settings
from src.domain.quota import DenialReason, Purpose, QuotaPolicy, RequestOutcome
from tests.database_name import database_name, require_test_database

pytestmark = pytest.mark.integration


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture(scope="module")
def database():
    name = database_name()
    url = make_url(get_settings().database_url).set(database=name)
    require_test_database(url.database)
    admin = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", hide_parameters=True
    )
    with admin.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": name},
        ).scalar()
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()

    with pytest.MonkeyPatch.context() as patch:
        # migrations/env.py reads the URL from settings; env vars override .env.
        patch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
        get_settings.cache_clear()
        try:
            require_test_database(make_url(get_settings().database_url).database)
            config = Config(str(ROOT / "alembic.ini"))
            command.upgrade(config, "head")
            engine = create_engine(url)
            yield engine, config
            engine.dispose()
        finally:
            get_settings.cache_clear()


@pytest.fixture
def engine(database):
    engine = database[0]
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE metadata.quota_ledger"))
    return engine


@pytest.fixture
def clock():
    return Clock()


def ledger(engine, clock, account="synthetic", daily=90, minute=8, live=0):
    return PostgresQuotaLedger(
        engine, QuotaPolicy(daily, minute, live), "api-football", account, clock
    )


def rows(engine):
    with engine.connect() as connection:
        return (
            connection.execute(text("SELECT * FROM metadata.quota_ledger"))
            .mappings()
            .all()
        )


def test_guard_refuses_non_test_databases():
    with pytest.raises(RuntimeError):
        require_test_database("football")


@pytest.mark.parametrize(
    "isolation", ["READ COMMITTED", "REPEATABLE READ", "AUTOCOMMIT"]
)
def test_concurrent_reservations_never_exceed_budget(engine, clock, isolation):
    shared = ledger(engine.execution_options(isolation_level=isolation), clock)
    barrier = Barrier(20)

    def attempt(_):
        barrier.wait(timeout=10)
        try:
            shared.reserve("fixtures")
        except QuotaExceeded as error:
            return error.reason
        return None

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(attempt, range(20)))
    assert results.count(None) == 8
    assert results.count(DenialReason.PER_MINUTE_BUDGET) == 12
    assert len(rows(engine)) == 8


def test_persists_across_instances_and_denial_records_nothing(engine, clock):
    ledger(engine, clock, daily=1).reserve("status")
    with pytest.raises(QuotaExceeded) as caught:
        ledger(engine, clock, daily=1).reserve("status")
    assert caught.value.reason is DenialReason.DAILY_BUDGET
    assert caught.value.retry_at == clock.now + timedelta(hours=24, microseconds=1)
    assert len(rows(engine)) == 1
    clock.now = caught.value.retry_at
    ledger(engine, clock, daily=1).reserve("status")


def test_crashed_reservation_still_counts(engine, clock):
    ledger(engine, clock, minute=1).reserve("fixtures")  # never completed
    assert rows(engine)[0]["outcome"] == "reserved"
    with pytest.raises(QuotaExceeded):
        ledger(engine, clock, minute=1).reserve("fixtures")


def test_complete_records_result_and_blocked_until_is_honoured(engine, clock):
    subject = ledger(engine, clock)
    until = clock.now + timedelta(hours=30)
    reservation = subject.reserve("fixtures")
    subject.complete(
        reservation,
        RequestOutcome.RATE_LIMITED,
        http_status=429,
        daily_remaining=50,
        minute_remaining=0,
        blocked_until=until,
    )
    row = rows(engine)[0]
    assert row["outcome"] == "rate_limited"
    assert (row["http_status"], row["daily_remaining"], row["minute_remaining"]) == (
        429,
        50,
        0,
    )
    assert row["completed_at"] == clock.now and row["blocked_until"] == until
    clock.now += timedelta(hours=25)  # beyond the usage window, still blocked
    with pytest.raises(QuotaExceeded) as caught:
        subject.reserve("fixtures")
    assert (caught.value.reason, caught.value.retry_at) == (DenialReason.BLOCKED, until)
    clock.now = until
    subject.reserve("fixtures")


def test_provider_reported_remaining_prevails(engine, clock):
    subject = ledger(engine, clock)
    reservation = subject.reserve("status")
    subject.complete(reservation, RequestOutcome.SUCCESS, daily_remaining=1)
    clock.now += timedelta(seconds=1)
    subject.reserve("status")
    with pytest.raises(QuotaExceeded) as caught:
        subject.reserve("status")
    assert caught.value.reason is DenialReason.PROVIDER_REMAINING


def test_persisted_minute_remaining_denies_until_the_window_passes(engine, clock):
    subject = ledger(engine, clock)
    reservation = subject.reserve("status")
    subject.complete(reservation, RequestOutcome.SUCCESS, minute_remaining=0)
    clock.now += timedelta(seconds=1)
    with pytest.raises(QuotaExceeded) as caught:
        ledger(engine, clock).reserve("status")
    assert caught.value.reason is DenialReason.PROVIDER_MINUTE_REMAINING
    assert caught.value.retry_at == clock.now + timedelta(seconds=59, microseconds=1)
    clock.now = caught.value.retry_at
    subject.reserve("status")


def test_accounts_are_isolated(engine, clock):
    first = ledger(engine, clock, account="synthetic-a", daily=1)
    second = ledger(engine, clock, account="synthetic-b", daily=1)
    reservation = first.reserve("status")
    second.reserve("status")
    with pytest.raises(LookupError):
        second.complete(reservation, RequestOutcome.SUCCESS)


def test_database_failure_propagates(clock):
    unreachable = create_engine(
        "postgresql+psycopg://synthetic:synthetic@127.0.0.1:1/football_test",
        connect_args={"connect_timeout": 2},
    )
    with pytest.raises(OperationalError):
        ledger(unreachable, clock).reserve("status")


@pytest.mark.parametrize(
    "column,value",
    [("outcome", "bogus"), ("daily_remaining", -1), ("minute_remaining", -1)],
)
def test_check_constraints(engine, clock, column, value):
    from sqlalchemy.exc import IntegrityError

    ledger(engine, clock).reserve("status")
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(f"UPDATE metadata.quota_ledger SET {column} = :value"),
            {"value": value},
        )


def test_the_purpose_is_stored_and_general_by_default(engine, clock):
    subject = ledger(engine, clock, live=50)
    subject.reserve("fixtures")
    clock.now += timedelta(seconds=1)
    subject.reserve("fixtures/live", purpose=Purpose.LIVE)
    stored = sorted((row["attempted_at"], row["purpose"]) for row in rows(engine))
    assert [purpose for _, purpose in stored] == ["general", "live"]


def test_concurrent_reservations_never_exceed_the_live_cap(engine, clock):
    # A high minute budget, so only the live share can deny.
    subject = ledger(engine, clock, daily=20, minute=10, live=3)
    barrier = Barrier(8)

    def attempt(_):
        barrier.wait(timeout=10)
        try:
            subject.reserve("fixtures/live", purpose=Purpose.LIVE)
        except QuotaExceeded as error:
            return error.reason
        return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(8)))
    assert results.count(None) == 3
    assert results.count(DenialReason.LIVE_BUDGET) == 5
    assert len(rows(engine)) == 3


@pytest.mark.parametrize(
    "full,free,reason",
    [
        (Purpose.LIVE, Purpose.GENERAL, DenialReason.LIVE_BUDGET),
        (Purpose.GENERAL, Purpose.LIVE, DenialReason.GENERAL_BUDGET),
    ],
)
def test_an_exhausted_purpose_leaves_the_other_working(
    engine, clock, full, free, reason
):
    subject = ledger(engine, clock, daily=4, live=2)
    subject.reserve("fixtures", purpose=full)
    subject.reserve("fixtures", purpose=full)
    with pytest.raises(QuotaExceeded) as caught:
        subject.reserve("fixtures", purpose=full)
    assert caught.value.reason is reason
    assert caught.value.retry_at == clock.now + timedelta(hours=24, microseconds=1)
    subject.reserve("fixtures", purpose=free)
    subject.reserve("fixtures", purpose=free)
    assert len(rows(engine)) == 4


def test_the_table_refuses_an_unknown_purpose(engine, clock):
    from sqlalchemy.exc import IntegrityError

    ledger(engine, clock).reserve("status")
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text("UPDATE metadata.quota_ledger SET purpose = 'x'"))


def test_migration_down_and_up(database):
    engine, config = database

    def has_table():
        return inspect(engine).has_table("quota_ledger", schema="metadata")

    command.downgrade(config, "0001")
    assert not has_table()
    command.upgrade(config, "head")
    assert has_table()
