"""Migration 0013, the job store and the worker on a test database. Synthetic data."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import event, inspect, text
from sqlalchemy.exc import DBAPIError

from football_api import dependencies
from football_api.main import app
from src.adapters.db.job_store import PostgresJobStore, create_job_engine
from src.adapters.db.read_engine import create_read_engine
from src.application.errors import DataUnavailable
from src.application.jobs import JobState, JobType
from src.config.settings import Settings
from src.pipelines.jobs import cli
from tests.fixture_rows import fixture_row
from tests.integration.test_gold_metrics import (
    calendar,
    engine,  # noqa: F401  (fixture: cleaned test database)
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)

pytestmark = pytest.mark.integration

KEY = "synthetic-key-1"
LEASE = timedelta(seconds=60)
REFRESH, FEATURES = JobType.REFRESH_METRICS, JobType.BUILD_FEATURES
CUT = (
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
    "WHERE datname = current_database() AND pid <> pg_backend_pid()"
)
EXPIRE = "UPDATE metadata.jobs SET lease_until = clock_timestamp() - interval '1 s'"


@pytest.fixture
def jobs_engine(engine):  # noqa: F811
    def clean():
        with engine.begin() as connection:
            connection.execute(text("TRUNCATE metadata.jobs"))

    clean()
    yield engine
    clean()


@pytest.fixture
def store(jobs_engine):
    return PostgresJobStore(jobs_engine)


def url_of(engine):  # noqa: F811
    return engine.url.render_as_string(hide_password=False)


def run(engine, statement):  # noqa: F811
    with engine.begin() as connection:
        return connection.execute(text(statement))


def rows(engine):  # noqa: F811
    with engine.connect() as connection:
        return connection.execute(
            text("SELECT * FROM metadata.jobs ORDER BY created_at")
        ).all()


def together(count, action):
    barrier = Barrier(count)

    def call(n):
        barrier.wait(timeout=10)
        return action(n)

    with ThreadPoolExecutor(count) as pool:
        return list(pool.map(call, range(count)))


def test_the_same_key_is_one_job(store, jobs_engine):
    first = store.add(KEY, REFRESH)
    assert (first.state, first.attempts) == (JobState.QUEUED, 0)
    assert store.add(KEY, REFRESH) == first
    # The store reports the stored type; the use case turns it into a conflict.
    assert store.add(KEY, FEATURES) == first
    assert store.job(first.id) == first
    assert store.job("00000000-0000-0000-0000-0000000000ff") is None
    assert len(rows(jobs_engine)) == 1


def test_concurrent_requests_with_one_key_make_one_job(store, jobs_engine):
    for round_ in range(5):
        found = together(8, lambda _: store.add(f"{KEY}-{round_}", REFRESH).id)
        assert len(set(found)) == 1
    assert len(rows(jobs_engine)) == 5


def test_a_key_being_inserted_by_someone_else_is_waited_for(store, jobs_engine):
    """The race made certain: the other insert is not committed yet."""
    with ThreadPoolExecutor(1) as pool:
        with jobs_engine.begin() as other:
            other.execute(
                text(
                    "INSERT INTO metadata.jobs (job_type, idempotency_key) "
                    "VALUES ('build_features', :key)"
                ),
                {"key": KEY},
            )
            pending = pool.submit(store.add, KEY, REFRESH)
            with pytest.raises(TimeoutError):
                pending.result(timeout=0.5)
        assert pending.result(timeout=5).type is FEATURES


def test_claims_go_in_order_and_each_job_to_one_worker(store):
    first, second = store.add(KEY, REFRESH), store.add("synthetic-key-2", FEATURES)
    claim = store.claim(LEASE)
    assert (claim.job_id, claim.type, claim.attempts) == (first.id, REFRESH, 1)
    assert store.claim(LEASE).job_id == second.id
    assert store.claim(LEASE) is None
    running = store.job(first.id)
    assert running.state is JobState.RUNNING and running.started_at


def test_many_workers_never_share_a_job(store):
    for round_ in range(5):
        store.add(f"{KEY}-{round_}", REFRESH)
        found = together(8, lambda _: store.claim(LEASE))
        assert len([claim for claim in found if claim]) == 1


def test_a_locked_row_is_skipped_not_waited_for(store, jobs_engine):
    store.add(KEY, REFRESH)
    # The pool is outside: a claim that did wait is released before it is joined.
    with ThreadPoolExecutor(1) as pool:
        with jobs_engine.begin() as other:
            other.execute(text("SELECT 1 FROM metadata.jobs FOR UPDATE"))
            assert pool.submit(store.claim, LEASE).result(timeout=3) is None


def test_a_dead_workers_job_is_recovered_and_the_old_one_is_ignored(store, jobs_engine):
    job = store.add(KEY, REFRESH)
    old = store.claim(LEASE)
    assert store.claim(LEASE) is None  # the lease is alive
    run(jobs_engine, EXPIRE)
    new = store.claim(LEASE)
    assert (new.job_id, new.attempts) == (job.id, 2) and new.token != old.token
    assert store.renew(old, LEASE) is False
    assert store.succeed(old) is False
    assert store.fail(old, "OldWorker") is None
    assert store.job(job.id).state is JobState.RUNNING
    assert store.succeed(new) is True
    done = store.job(job.id)
    assert done.state is JobState.SUCCEEDED and done.finished_at
    assert done.error_code is None
    assert store.fail(new, "Late") is None and store.claim(LEASE) is None


def test_renewing_keeps_the_lease(store, jobs_engine):
    store.add(KEY, REFRESH)
    claim = store.claim(LEASE)
    run(jobs_engine, EXPIRE)
    assert store.renew(claim, LEASE) is True
    assert store.claim(LEASE) is None


def test_three_failures_end_the_job(store):
    job = store.add(KEY, REFRESH)
    states = [store.fail(store.claim(LEASE), f"Failure{n}") for n in (1, 2, 3)]
    assert states == [JobState.QUEUED, JobState.QUEUED, JobState.FAILED]
    assert store.claim(LEASE) is None
    done = store.job(job.id)
    assert (done.attempts, done.error_code) == (3, "Failure3") and done.finished_at


def test_three_dead_workers_end_the_job(store, jobs_engine):
    job = store.add(KEY, REFRESH)
    for _ in range(3):
        last = store.claim(LEASE)
        run(jobs_engine, EXPIRE)
    assert store.claim(LEASE) is None  # no fourth attempt
    closed = store.close_abandoned()
    assert (closed.job_id, closed.attempts) == (job.id, 3)
    assert store.close_abandoned() is None
    done = store.job(job.id)
    assert (done.state, done.attempts) == (JobState.FAILED, 3)
    assert done.error_code == "LeaseExpired"
    assert store.succeed(last) is False


@pytest.mark.parametrize(
    "change",
    [
        "job_type = 'ingest'",
        "state = 'done'",
        "attempts = 4",
        "attempts = -1",
        "idempotency_key = 'a b c d e'",
        "idempotency_key = 'short'",
        "state = 'running'",  # without a lease
        "lease_token = gen_random_uuid()",  # a lease without running
        "state = 'succeeded'",  # without finished_at
        "error_code = 'could not open /x'",
        "state = 'failed', finished_at = now()",  # without a code
    ],
)
def test_the_table_refuses_impossible_rows(store, jobs_engine, change):
    store.add(KEY, REFRESH)
    with pytest.raises(DBAPIError, match="violates check"):
        run(jobs_engine, f"UPDATE metadata.jobs SET {change}")


def test_migration_0013_is_reversible_but_keeps_pending_jobs(
    store, jobs_engine, database  # noqa: F811
):
    config = database[1]
    store.add(KEY, REFRESH)
    with pytest.raises(RuntimeError, match="pending"):
        command.downgrade(config, "0012")
    store.succeed(store.claim(LEASE))
    command.downgrade(config, "0012")
    tables = set(inspect(jobs_engine).get_table_names(schema="metadata"))
    command.upgrade(config, "head")
    assert "jobs" not in tables and "quota_ledger" in tables
    assert "jobs" in inspect(jobs_engine).get_table_names(schema="metadata")


def work(engine, *arguments):  # noqa: F811
    settings = Settings(database_url=url_of(engine))
    return cli.main(["work", "--drain", *arguments], settings=settings)


def season_rows(engine, season):  # noqa: F811
    kickoff = f"{season}-09-01T14:00:00+00:00"
    calendar(engine, fixture_row(season, kickoff=kickoff), season=season)


def test_drain_runs_both_types(store, jobs_engine, capsys):
    season_rows(jobs_engine, 2023)
    season_rows(jobs_engine, 2024)
    metrics = store.add(KEY, REFRESH)
    features = store.add("synthetic-key-2", FEATURES)
    assert work(jobs_engine) == 0
    for job in (metrics, features):
        done = store.job(job.id)
        assert (done.state, done.attempts) == (JobState.SUCCEEDED, 1)
    with jobs_engine.connect() as connection:
        with_metrics = connection.execute(
            text("SELECT count(*) FROM gold.team_match_metrics")
        ).scalar()
        featured = (
            connection.execute(
                text(
                    "SELECT s.label FROM gold.match_features m "
                    "JOIN silver.fixtures f USING (fixture_id) "
                    "JOIN silver.seasons s USING (season_id)"
                )
            )
            .scalars()
            .all()
        )
    # Metrics cover every season; features keep 2024/25 sealed.
    assert with_metrics == 4 and featured == ["2023"]
    assert "Terminados: 2. Fallidos: 0." in capsys.readouterr().out


def test_drain_retries_three_times_and_reports_a_neutral_code(
    store, jobs_engine, monkeypatch, capsys
):
    def fail(engine):  # noqa: F811
        raise ValueError(url_of(engine))

    monkeypatch.setattr("src.pipelines.jobs.handlers.refresh_team_match_metrics", fail)
    job = store.add(KEY, REFRESH)
    assert work(jobs_engine) == 1
    done = store.job(job.id)
    assert (done.state, done.attempts, done.error_code) == (
        JobState.FAILED,
        3,
        "ValueError",
    )
    printed = capsys.readouterr()
    assert "ValueError" in printed.out
    assert "postgresql" not in printed.out + printed.err


def test_drain_counts_the_abandoned_job_it_closes(store, jobs_engine, capsys):
    store.add(KEY, REFRESH)
    for _ in range(3):
        store.claim(LEASE)
        run(jobs_engine, EXPIRE)
    assert work(jobs_engine) == 1
    assert "Fallidos: 1." in capsys.readouterr().out


def test_the_worker_outlives_a_lost_connection(store, jobs_engine, monkeypatch, capsys):
    """Killed between two polls, as in a server restart. Then Ctrl+C ends it."""
    job, waits = store.add(KEY, REFRESH), []

    def wait(_):
        waits.append(1)
        if len(waits) == 1:
            store.add("synthetic-key-2", REFRESH)
            run(jobs_engine, CUT)
            jobs_engine.dispose()  # the connections of the test died too
        elif len(waits) > 5 or all(r.state == "succeeded" for r in rows(jobs_engine)):
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", wait)
    settings = Settings(database_url=url_of(jobs_engine))
    assert cli.main(["work"], settings=settings) == 1
    printed = capsys.readouterr()
    assert store.job(job.id).state is JobState.SUCCEEDED
    assert printed.out.count("terminado.") == 2
    assert printed.err.count("Base de datos no disponible") == 1
    assert "Interrumpido." in printed.err and "postgresql" not in printed.err


def test_the_worker_outlives_a_connection_lost_during_its_first_job(
    store, jobs_engine, monkeypatch, capsys
):
    job, runs = store.add(KEY, REFRESH), []

    def refresh(engine):  # noqa: F811
        runs.append(1)
        if len(runs) == 1:
            run(jobs_engine, CUT)
            jobs_engine.dispose()

    def wait(_):
        if store.job(job.id).state is JobState.SUCCEEDED or len(runs) > 2:
            raise KeyboardInterrupt
        run(jobs_engine, EXPIRE)

    target = "src.pipelines.jobs.handlers.refresh_team_match_metrics"
    monkeypatch.setattr(target, refresh)
    monkeypatch.setattr(cli.time, "sleep", wait)
    settings = Settings(database_url=url_of(jobs_engine))
    assert cli.main(["work"], settings=settings) == 1
    done = store.job(job.id)
    assert (done.state, done.attempts) == (JobState.SUCCEEDED, 2)
    assert "se reintentará" in capsys.readouterr().err


def test_drain_waits_for_a_job_another_worker_holds(
    store, jobs_engine, monkeypatch, capsys
):
    job, waits = store.add(KEY, REFRESH), []
    store.claim(LEASE)

    def wait(_):
        waits.append(1)
        if len(waits) == 2:  # the other worker died
            run(jobs_engine, EXPIRE)

    monkeypatch.setattr(cli.time, "sleep", wait)
    assert work(jobs_engine) == 0
    done = store.job(job.id)
    assert (done.state, done.attempts, len(waits)) == (JobState.SUCCEEDED, 2, 2)
    assert capsys.readouterr().out.count("otro worker") == 1


def test_a_worker_that_never_reached_the_database_stops(capsys):
    settings = Settings(database_url="postgresql+psycopg://fip:x@127.0.0.1:1/x_test")
    assert cli.main(["work"], settings=settings) == 1
    assert "Base de datos no disponible" in capsys.readouterr().err


def test_drain_with_nothing_to_do(jobs_engine):
    assert work(jobs_engine) == 0


@pytest.fixture
def client(jobs_engine):
    reader = create_read_engine(url_of(jobs_engine))
    writer = create_job_engine(url_of(jobs_engine))
    app.dependency_overrides[dependencies.get_engine] = lambda: reader
    app.dependency_overrides[dependencies.get_job_engine] = lambda: writer
    app.dependency_overrides[dependencies.get_jobs_enabled] = lambda: True
    yield TestClient(app, base_url="http://127.0.0.1")
    app.dependency_overrides.clear()
    reader.dispose()
    writer.dispose()


def post(client, key=KEY, kind="refresh_metrics"):
    return client.post(
        "/api/v1/jobs",
        json={"type": kind, "idempotency_key": key},
        headers={"origin": "http://localhost:5173"},
    )


def test_over_http_the_api_only_enqueues(client, jobs_engine):
    accepted = post(client)
    assert accepted.status_code == 202
    assert accepted.json()["state"] == "queued"
    path = f"/api/v1/jobs/{accepted.json()['job_id']}"
    assert client.get(path).json()["attempts"] == 0
    assert post(client, kind="build_features").status_code == 409
    assert work(jobs_engine) == 0
    assert client.get(path).json()["state"] == "succeeded"
    assert post(client).json() == accepted.json() | {"state": "succeeded"}


def test_concurrent_posts_make_one_job(client, jobs_engine):
    kinds = ("refresh_metrics", "build_features")
    found = together(8, lambda n: post(client, kind=kinds[n % 2]))
    accepted = [r.json()["job_id"] for r in found if r.status_code == 202]
    assert len(set(accepted)) == 1 and len(accepted) == 4
    assert [r.status_code for r in found].count(409) == 4
    assert len(rows(jobs_engine)) == 1


def test_reading_a_job_is_a_read_only_transaction(jobs_engine):
    reader, seen = create_read_engine(url_of(jobs_engine)), []

    def record(connection, *_):
        seen.append(connection.get_execution_options().get("postgresql_readonly"))

    event.listen(reader, "before_cursor_execute", record)
    assert PostgresJobStore(reader).job("00000000-0000-0000-0000-0000000000ff") is None
    reader.dispose()
    assert seen == [True]


def test_without_the_migration_or_the_server_it_is_unavailable(
    jobs_engine, database  # noqa: F811
):
    config = database[1]
    store = PostgresJobStore(jobs_engine)
    command.downgrade(config, "0012")
    try:
        with pytest.raises(DataUnavailable):
            store.add(KEY, REFRESH)
        with pytest.raises(DataUnavailable):
            store.job("00000000-0000-0000-0000-0000000000ff")
    finally:
        command.upgrade(config, "head")
    closed = create_job_engine("postgresql+psycopg://fip:x@127.0.0.1:1/football_test")
    with pytest.raises(DataUnavailable):
        PostgresJobStore(closed).add(KEY, REFRESH)
    closed.dispose()
