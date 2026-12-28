"""Raw payload store and ingestion flows on football_test. All data is synthetic."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import groupby, permutations
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.script import ScriptDirectory
from pydantic import SecretStr
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from src.adapters.db.quota_ledger import PostgresQuotaLedger
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.application.ingest_seasons import IngestSeasons, plan_pending
from src.application.ports import FetchedPayload, PayloadSource, RawPayload, RunState
from src.config.settings import Settings
from src.domain.quota import QuotaPolicy, RequestOutcome
from src.pipelines.ingestion import cli
from tests.database_name import require_test_database
from tests.integration.test_quota_ledger import (
    Clock,
    database,  # noqa: F401  (fixture: guarded, migrated football_test)
)

pytestmark = pytest.mark.integration

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
KEY = "synthetic-secret-key-123"
# CASCADE: silver and its lineage reference bronze and the runs.
TRUNCATE = (
    "TRUNCATE bronze.raw_payloads, metadata.ingestion_runs, metadata.quota_ledger "
    "CASCADE"
)


@pytest.fixture
def engine(database):  # noqa: F811
    engine = database[0]
    require_test_database(engine.url.database)

    def clean():
        with engine.begin() as connection:
            connection.execute(text(TRUNCATE))

    clean()
    yield engine
    clean()


def rows(engine, table):
    with engine.connect() as connection:
        return connection.execute(text(f"SELECT * FROM {table}")).mappings().all()


def payload(response, season=2024):
    return RawPayload(
        "api_football",
        "fixtures",
        {"season": season, "league": 39},
        NOW,
        PayloadSource.API,
        len(response),
        response,
    )


def season_rows(league, season):
    return [
        {
            "fixture": {"id": league * 10000 + season},
            "league": dict(id=league, season=season),
        }
    ]


def test_identical_content_is_a_no_op_and_changes_are_new_rows(engine):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    original = [{"b": 1, "a": "Atlético"}]
    assert store.save(run_id, payload(original)) is True
    assert store.save(run_id, payload([{"a": "Atlético", "b": 1}])) is False
    assert store.save(run_id, payload([{"b": 2, "a": "Atlético"}])) is True
    saved = rows(engine, "bronze.raw_payloads")
    assert len(saved) == 2
    canonical = '[{"a":"Atlético","b":1}]'.encode()
    assert {r["sha256"] for r in saved} >= {hashlib.sha256(canonical).hexdigest()}
    assert original in [r["payload"] for r in saved]
    assert store.stored_params("api_football", "fixtures") == [
        {"league": 39, "season": 2024}
    ]
    assert store.stored_params("api_football", "teams") == []


def test_each_payload_is_committed_before_the_run_finishes(engine):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    store.save(run_id, payload([{"n": 1}]))
    # A separate connection sees it while the run is still open.
    assert len(rows(engine, "bronze.raw_payloads")) == 1
    [run] = rows(engine, "metadata.ingestion_runs")
    assert (run["state"], run["finished_at"]) == ("running", None)
    store.finish_run(run_id, RunState.FAILED, 2, 1, "RuntimeError")
    [run] = rows(engine, "metadata.ingestion_runs")
    assert (run["state"], run["request_count"], run["stored_count"]) == (
        "failed",
        2,
        1,
    )
    assert run["error_code"] == "RuntimeError" and run["finished_at"] is not None


def test_unknown_run_is_rejected(engine):
    store = PostgresRawPayloadStore(engine)
    with pytest.raises(LookupError):
        store.finish_run(uuid4(), RunState.SUCCEEDED, 0, 0)
    with pytest.raises(IntegrityError):
        store.save(uuid4(), payload([{"n": 1}]))


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE metadata.ingestion_runs SET state = 'bogus'",
        "UPDATE metadata.ingestion_runs SET request_count = -1",
        "UPDATE metadata.ingestion_runs SET stored_count = -1",
        "UPDATE bronze.raw_payloads SET source = 'bogus'",
        "UPDATE bronze.raw_payloads SET results = -1",
    ],
)
def test_check_constraints(engine, statement):
    store = PostgresRawPayloadStore(engine)
    store.save(store.start_run("api_football", "synthetic"), payload([{"n": 1}]))
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text(statement))


def app_settings(engine):
    url = engine.url.render_as_string(hide_password=False)
    return Settings(
        _env_file=None,
        database_url=url,
        api_football_enabled=True,
        api_football_key=SecretStr(KEY),
    )


@pytest.fixture
def policy(tmp_path):
    path = tmp_path / "policies.yaml"
    path.write_text(
        "scope:\n  league_allowlist: [premier_league, la_liga]\n"
        "  season_allowlist: [2024]\n",
        encoding="utf-8",
    )
    return path


def test_import_then_dry_run_shows_nothing_pending(engine, policy, tmp_path, capsys):
    for league in (39, 140):
        (tmp_path / f"fixtures_{league}_2024.json").write_text(
            json.dumps(
                {
                    "observed_at": NOW.isoformat(),
                    "results": 1,
                    "response": season_rows(league, 2024),
                }
            ),
            encoding="utf-8",
        )
    (tmp_path / "leagues.json").write_text("[]", encoding="utf-8")
    settings = app_settings(engine)
    args = ["import-local", "--dir", str(tmp_path)]
    assert cli.main(args, settings=settings, policy_path=policy) == 0
    assert cli.main(args, settings=settings, policy_path=policy) == 0
    assert cli.main(["seasons"], settings=settings, policy_path=policy) == 0
    output = capsys.readouterr().out
    assert "Guardados: 2. Sin cambios: 0" in output
    assert "Guardados: 0. Sin cambios: 2" in output
    assert "Solicitudes que se usarían: 0" in output
    saved = rows(engine, "bronze.raw_payloads")
    assert {(r["source"], r["observed_at"]) for r in saved} == {("local_import", NOW)}
    assert rows(engine, "metadata.quota_ledger") == []


def reply(request):
    league = int(request.url.params["league"])
    season = int(request.url.params["season"])
    return httpx.Response(
        200,
        json={
            "errors": [],
            "results": 1,
            "paging": {"current": 1, "total": 1},
            "response": season_rows(league, season),
        },
    )


def test_execute_end_to_end_with_the_real_ledger(engine, policy, capsys):
    settings = app_settings(engine)
    args = ["seasons", "--execute"]
    code = cli.main(
        args,
        settings=settings,
        policy_path=policy,
        transport=httpx.MockTransport(reply),
    )
    assert code == 0
    assert KEY not in capsys.readouterr().out
    attempts = rows(engine, "metadata.quota_ledger")
    assert {
        (a["provider"], a["account_alias"], a["endpoint"], a["outcome"])
        for a in attempts
    } == {("api_football", "default", "fixtures", "success")}
    assert len(attempts) == len(rows(engine, "bronze.raw_payloads")) == 2
    [run] = rows(engine, "metadata.ingestion_runs")
    assert (run["state"], run["request_count"], run["stored_count"]) == (
        "succeeded",
        2,
        2,
    )


def test_exhausted_daily_budget_exits_stopped(engine, policy, capsys):
    settings = app_settings(engine).model_copy(
        update={"api_football_daily_budget": 1, "api_football_live_reserve": 0}
    )
    code = cli.main(
        ["seasons", "--execute"],
        settings=settings,
        policy_path=policy,
        transport=httpx.MockTransport(reply),
    )
    assert code == 3
    assert "la_liga 2024" in capsys.readouterr().out
    assert [r["state"] for r in rows(engine, "metadata.ingestion_runs")] == ["stopped"]
    assert len(rows(engine, "bronze.raw_payloads")) == 1


def season_file(directory, league, extra="1"):
    body = json.dumps(
        {
            "observed_at": NOW.isoformat(),
            "results": 1,
            "response": [season_rows(league, 2024)[0] | {"extra": "EXTRA"}],
        }
    ).replace('"EXTRA"', extra)
    (directory / f"fixtures_{league}_2024.json").write_text(body, encoding="utf-8")


@pytest.mark.parametrize("extra", ["1e400", '"a\\u0000b"', '"\\ud800"'])
def test_import_skips_an_unstorable_file_and_continues(
    engine, policy, tmp_path, capsys, extra
):
    season_file(tmp_path, 140, extra)  # sorts before the good one
    season_file(tmp_path, 39)
    code = cli.main(
        ["import-local", "--dir", str(tmp_path)],
        settings=app_settings(engine),
        policy_path=policy,
    )
    output = capsys.readouterr()
    assert code == 1
    assert "Archivo inválido, omitido: fixtures_140_2024.json" in output.err
    assert "Guardados: 1." in output.out
    [saved] = rows(engine, "bronze.raw_payloads")
    assert saved["canonical_params"]["league"] == 39


def plan_error(request):
    if request.url.params["league"] != "39":
        return reply(request)
    return httpx.Response(
        200,
        json={
            "errors": {"plan": KEY},
            "results": 0,
            "paging": {"current": 1, "total": 1},
            "response": [],
        },
    )


def test_plan_error_rejects_one_season_and_exits_failed(engine, policy, capsys):
    code = cli.main(
        ["seasons", "--execute"],
        settings=app_settings(engine),
        policy_path=policy,
        transport=httpx.MockTransport(plan_error),
    )
    output = capsys.readouterr()
    assert code == 1
    assert "Rechazadas: 1" in output.out
    assert "premier_league 2024: ProviderPlanError" in output.out
    assert "La ingesta falló: ProviderPlanError." in output.err
    assert KEY not in output.out + output.err
    [saved] = rows(engine, "bronze.raw_payloads")
    assert saved["canonical_params"]["league"] == 140


def test_quota_stop_after_a_rejection_exits_stopped(engine, policy, capsys):
    settings = app_settings(engine).model_copy(
        update={"api_football_daily_budget": 1, "api_football_live_reserve": 0}
    )
    code = cli.main(
        ["seasons", "--execute"],
        settings=settings,
        policy_path=policy,
        transport=httpx.MockTransport(plan_error),
    )
    output = capsys.readouterr().out
    assert code == 3
    assert "premier_league 2024: ProviderPlanError" in output
    assert "Detenido por cuota" in output
    assert [r["state"] for r in rows(engine, "metadata.ingestion_runs")] == ["stopped"]


def test_minute_budget_waits_with_the_real_ledger(engine):
    clock = Clock()
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        clock.now += timedelta(seconds=seconds)

    ledger = PostgresQuotaLedger(
        engine, QuotaPolicy(90, 2), "api_football", "default", clock
    )

    class Provider:
        name = "api_football"
        endpoint = "fixtures"

        def fetch(self, params):
            ledger.complete(ledger.reserve("fixtures"), RequestOutcome.SUCCESS)
            data = season_rows(params["league"], params["season"])
            return FetchedPayload(data, 1, 1, clock.now)

    def params_for(competition, season):
        return {"league": 39, "season": season}

    pending = plan_pending(["premier_league"], [2022, 2023, 2024], params_for, [])
    store = PostgresRawPayloadStore(engine)
    report = IngestSeasons(store, Provider(), sleep=sleep, clock=clock).execute(
        pending, "synthetic"
    )
    assert report.state is RunState.SUCCEEDED and report.stored_count == 3
    assert len(sleeps) == 1 and sleeps[0] == pytest.approx(61, abs=0.001)


def test_migration_down_and_up(database):  # noqa: F811
    engine, config = database

    def tables():
        inspector = inspect(engine)
        return (
            inspector.has_table("ingestion_runs", schema="metadata"),
            inspector.has_table("raw_payloads", schema="bronze"),
            "bronze" in inspector.get_schema_names(),
        )

    command.downgrade(config, "0002")
    assert tables() == (False, False, False)
    command.upgrade(config, "head")
    assert tables() == (True, True, True)


A, B = [{"n": 1}], [{"n": 2}]


def observed(response, day, season=2024):
    return replace(payload(response, season), observed_at=NOW + timedelta(days=day))


def test_returning_content_is_stored_and_reimports_are_not(engine):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    history = [observed(A, 0), observed(B, 1), observed(A, 2)]
    assert [store.save(run_id, item) for item in history] == [True, True, True]
    for order in permutations(history):
        assert [store.save(run_id, item) for item in order] == [False] * 3
    # The same content observed again, with nothing in between.
    assert not store.save(run_id, observed(A, 3))
    assert len(rows(engine, "bronze.raw_payloads")) == 3


def test_other_params_do_not_count_as_the_previous_content(engine):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    assert store.save(run_id, observed(A, 0))
    assert store.save(run_id, observed(A, 1, season=2023))


def test_two_contents_at_the_same_instant_are_stored_once(engine):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    both = [observed(A, 0), observed(B, 0)]
    assert [store.save(run_id, item) for item in both] == [True, True]
    assert [store.save(run_id, item) for item in both] == [False, False]


def test_concurrent_saves_store_one_copy(engine):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    workers = 4
    barrier = Barrier(workers, timeout=10)

    def save(season):
        barrier.wait()
        return store.save(run_id, observed(A, 0, season))

    with ThreadPoolExecutor(workers) as pool:
        for season in range(2000, 2020):
            assert sorted(pool.map(save, [season] * workers)) == [
                False,
                False,
                False,
                True,
            ]


def test_downgrade_refuses_to_drop_repeated_content(engine, database):  # noqa: F811
    config = database[1]
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    for day, response in enumerate((A, B, A)):
        store.save(run_id, observed(response, day))
    with pytest.raises(RuntimeError, match="repeated content"):
        command.downgrade(config, "0005")
    # One transaction: the steps above 0005 are rolled back with the refused one.
    assert len(rows(engine, "bronze.raw_payloads")) == 3
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version"))
        head = ScriptDirectory.from_config(config).get_current_head()
        assert version.scalar_one() == head


C = [{"n": 3}]


def history(engine):
    """Contents in observation order, consecutive repeats merged."""
    with engine.connect() as connection:
        found = connection.execute(
            text("SELECT payload FROM bronze.raw_payloads ORDER BY observed_at")
        ).scalars()
        return [content for content, _ in groupby(found)]


def test_a_late_payload_restores_the_content_it_interrupted(engine):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    assert store.save(run_id, observed(A, 0))
    assert not store.save(run_id, observed(A, 3))
    assert store.save(run_id, observed(B, 1))
    saved = rows(engine, "bronze.raw_payloads")
    assert sorted((r["observed_at"], r["payload"]) for r in saved) == [
        (NOW, A),
        (NOW + timedelta(days=1), B),
        (NOW + timedelta(days=3), A),
    ]
    assert len({r["sha256"] for r in saved}) == 2


def test_any_import_order_gives_the_same_history_and_reimports_nothing(engine):
    store = PostgresRawPayloadStore(engine)
    seen = [
        observed(A, 0),
        observed(B, 1),
        observed(A, 1.5),
        observed(C, 2),
        observed(A, 3),
    ]
    for order in permutations(seen):
        with engine.begin() as connection:
            connection.execute(text(TRUNCATE))
        run_id = store.start_run("api_football", "synthetic")
        for item in order:
            store.save(run_id, item)
        assert history(engine) == [A, B, A, C, A]
        count = len(rows(engine, "bronze.raw_payloads"))
        assert not any(store.save(run_id, item) for item in reversed(order))
        assert len(rows(engine, "bronze.raw_payloads")) == count


def test_a_repeat_at_the_late_instant_restores_nothing(engine):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    seen = [observed(A, 0), observed(A, 1), observed(B, 1)]
    assert [store.save(run_id, item) for item in seen] == [True, False, True]
    assert [store.save(run_id, item) for item in seen] == [False] * 3
    assert len(rows(engine, "bronze.raw_payloads")) == 2


def test_downgrade_0007_keeps_payloads_and_upgrade_backfills(
    engine, database  # noqa: F811
):
    config = database[1]
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    seen = [observed(A, 0), observed(B, 1)]
    for item in seen:
        store.save(run_id, item)
    command.downgrade(config, "0006")
    assert not inspect(engine).has_table("raw_observations", schema="bronze")
    assert len(rows(engine, "bronze.raw_payloads")) == 2
    command.upgrade(config, "head")
    assert len(rows(engine, "bronze.raw_observations")) == 2
    assert not any(store.save(run_id, item) for item in seen)
