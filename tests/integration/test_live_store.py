"""Migration 0014 and the live store on a test database. All data is synthetic."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import timedelta
from threading import Barrier, BrokenBarrierError

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from src.adapters.db.live_store import PostgresLiveStore
from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.api_football_fixtures import (
    ApiFootballDateFixtureParser,
    ApiFootballFixtureParser,
)
from src.adapters.providers.api_football_live import parse_live
from src.application.ports import LiveSighting, PayloadSource, RawPayload
from src.application.transform import TransformPayloads
from tests.fake_registry import version
from tests.fixture_rows import fixture_row
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_registry_store import clean_registry
from tests.integration.test_silver_store import CLEAN, NOW
from tests.live_rows import card, live_row

pytestmark = pytest.mark.integration

LIVE = {"live": "all"}
GUARDED = ("ml.live_predictions", "silver.live_states")
LIVE_TABLES = (*GUARDED, "metadata.live_changes", "silver.live_observations")


def wipe(engine):
    """The append-only triggers are lifted only to empty a test database."""
    with engine.begin() as connection:
        for table in GUARDED:
            connection.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER USER"))
        connection.execute(
            text(f"TRUNCATE {', '.join(LIVE_TABLES)}, metadata.live_worker")
        )
        for table in GUARDED:
            connection.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER USER"))
    clean_registry(engine)
    with engine.begin() as connection:
        connection.execute(text(CLEAN))


@pytest.fixture
def engine(database):  # noqa: F811
    engine = database[0]
    wipe(engine)
    yield engine
    wipe(engine)


def rows(engine, statement):
    with engine.connect() as connection:
        return connection.execute(text(statement)).mappings().all()


def run(engine, statement):
    with engine.begin() as connection:
        connection.execute(text(statement))


def save(engine, endpoint, params, response, observed_at):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    store.save(
        run_id,
        RawPayload(
            "api_football",
            endpoint,
            params,
            observed_at,
            PayloadSource.API,
            len(response),
            response,
        ),
    )


def publish(engine, parser):
    store = PostgresRawPayloadStore(engine)
    return TransformPayloads(store, PostgresSilverStore(engine), [parser]).execute(
        "api_football", "synthetic"
    )


@pytest.fixture
def calendar(engine):
    """Two synthetic matches known to silver before anything is live."""
    day = [
        fixture_row(
            fixture_id,
            home=home,
            away=home + 1,
            status="NS",
            fulltime=(None, None),
            season=2026,
        )
        for fixture_id, home in ((1000, 1), (1001, 3))
    ]
    save(engine, "fixtures/date", {"date": "2027-01-02"}, day, NOW)
    publish(engine, ApiFootballDateFixtureParser())
    return engine


def see(engine, minutes, *response):
    """One poll: bronze first, then the live store, as the worker will."""
    observed_at = NOW + timedelta(minutes=minutes)
    save(engine, "fixtures/live", LIVE, list(response), observed_at)
    readings = parse_live(list(response)).readings
    return PostgresLiveStore(engine).record(
        LiveSighting("api_football", LIVE, observed_at, readings)
    )


def states(engine, external=1000):
    return rows(
        engine,
        "SELECT s.* FROM silver.live_states s "
        "JOIN silver.fixture_external_ids e USING (fixture_id) "
        f"WHERE e.external_id = '{external}' ORDER BY revision_no",
    )


def current(engine, external=1000):
    [row] = rows(
        engine,
        "SELECT s.* FROM silver.current_live_states s "
        "JOIN silver.fixture_external_ids e USING (fixture_id) "
        f"WHERE e.external_id = '{external}'",
    )
    return row


def count(engine, table):
    return rows(engine, f"SELECT count(*) AS n FROM {table}")[0]["n"]


def test_the_date_reader_uses_the_silver_fixture_path(calendar):
    assert count(calendar, "silver.fixtures") == 2
    assert count(calendar, "silver.teams") == 4
    [season] = rows(calendar, "SELECT label FROM silver.seasons")
    assert season["label"] == "2026"
    assert count(calendar, "bronze.quarantine") == 0
    # The season parser must not pick these payloads up.
    assert publish(calendar, ApiFootballFixtureParser()).payloads == 0


def test_a_first_sighting_stores_state_observation_and_change(calendar):
    result = see(calendar, 1, live_row(goals=(1, 0), events=None))
    assert (result.observations, result.states, result.unknown) == (1, 1, ())
    [state] = states(calendar)
    assert (state["revision_no"], state["status"], state["elapsed"]) == (1, "1H", 10)
    assert (state["home_goals"], state["away_goals"]) == (1, 0)
    assert state["home_red_cards"] is None and state["away_red_cards"] is None
    assert not state["minute_regressed"] and not state["score_corrected"]
    assert state["payload_id"] is not None
    [change] = rows(calendar, "SELECT * FROM metadata.live_changes")
    assert change["change_type"] == "state"
    assert change["fixture_id"] == state["fixture_id"]


def test_an_unchanged_answer_only_adds_an_observation(calendar):
    see(calendar, 1, live_row())
    result = see(calendar, 6, live_row())  # bronze keeps one payload for both
    assert (result.observations, result.states) == (1, 0)
    assert count(calendar, "silver.live_states") == 1
    assert count(calendar, "silver.live_observations") == 2
    assert count(calendar, "metadata.live_changes") == 1
    assert current(calendar)["observed_at"] == NOW + timedelta(minutes=6)


def test_the_same_sighting_twice_changes_nothing(calendar):
    see(calendar, 1, live_row())
    result = see(calendar, 1, live_row())
    assert (result.observations, result.states) == (0, 0)
    assert count(calendar, "silver.live_observations") == 1
    assert count(calendar, "metadata.live_changes") == 1


def test_a_disallowed_goal_is_a_new_revision_marked_corrected(calendar):
    see(calendar, 1, live_row(elapsed=10, goals=(1, 0)))
    see(calendar, 6, live_row(elapsed=15, goals=(0, 0)))
    see(calendar, 11, live_row(elapsed=15, goals=(0, 0)))
    found = [(s["home_goals"], s["score_corrected"]) for s in states(calendar)]
    assert found == [(1, False), (0, True)]
    assert current(calendar)["home_goals"] == 0


def test_a_minute_going_back_is_stored_and_marked(calendar):
    see(calendar, 1, live_row(elapsed=30))
    see(calendar, 6, live_row(elapsed=28))
    assert [s["minute_regressed"] for s in states(calendar)] == [False, True]


def test_a_late_answer_is_kept_but_never_replaces_a_newer_one(calendar):
    see(calendar, 10, live_row(elapsed=30, goals=(1, 0)))
    result = see(calendar, 5, live_row(elapsed=25, goals=(0, 0)))
    assert result.states == 1
    latest = current(calendar)
    assert (latest["revision_no"], latest["elapsed"]) == (1, 30)
    assert latest["home_goals"] == 1
    # Nothing came before the late one, so it corrects nothing.
    late = states(calendar)[1]
    assert not late["score_corrected"] and not late["minute_regressed"]


def test_red_cards_are_stored_when_the_events_come(calendar):
    see(calendar, 1, live_row(events=None))
    see(calendar, 6, live_row(events=[card(2, 7)]))
    found = [(s["home_red_cards"], s["away_red_cards"]) for s in states(calendar)]
    assert found == [(None, None), (0, 1)]


def test_an_unknown_fixture_is_reported_and_skipped(calendar):
    result = see(calendar, 1, live_row(5555, home=80, away=81), live_row())
    assert (result.observations, result.states, result.unknown) == (1, 1, ("5555",))
    assert count(calendar, "silver.fixtures") == 2


def test_a_sighting_without_its_bronze_payload_stores_nothing(calendar):
    readings = parse_live([live_row()]).readings
    with pytest.raises(LookupError):
        PostgresLiveStore(calendar).record(
            LiveSighting("api_football", LIVE, NOW, readings)
        )
    assert count(calendar, "silver.live_observations") == 0


def in_play(engine):
    PostgresModelRegistry(engine).add(
        [(version("live-a", family="live", phase="in_play"), [])]
    )


def insert_prediction(engine, values):
    run(
        engine,
        "INSERT INTO ml.live_predictions "
        "(state_id, version_id, p_home, p_draw, p_away, unavailable_reason) "
        f"SELECT state_id, 'live-a', {values} FROM silver.live_states "
        "ORDER BY state_id LIMIT 1",
    )


def seen_with_model(engine):
    see(engine, 1, live_row())
    in_play(engine)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE silver.live_states SET elapsed = 1",
        "DELETE FROM silver.live_states",
        "TRUNCATE silver.live_states CASCADE",
        "UPDATE ml.live_predictions SET p_home = p_home",
        "DELETE FROM ml.live_predictions",
        "TRUNCATE ml.live_predictions",
    ],
)
def test_states_and_predictions_are_append_only(calendar, statement):
    seen_with_model(calendar)
    insert_prediction(calendar, "0.5, 0.3, 0.2, NULL")
    with pytest.raises(DBAPIError, match="append-only"):
        run(calendar, statement)


@pytest.mark.parametrize("values", ["NULL, NULL, NULL, 'red_card'", "1, 0, 0, NULL"])
def test_a_prediction_holds_probabilities_or_a_reason(calendar, values):
    seen_with_model(calendar)
    insert_prediction(calendar, values)
    assert count(calendar, "ml.live_predictions") == 1


@pytest.mark.parametrize(
    "values",
    [
        "NULL, NULL, NULL, NULL",
        "0.5, 0.3, 0.2, 'red_card'",
        "0.5, NULL, 0.5, NULL",
        "0.5, 0.3, 0.3, NULL",
        "1.5, -0.5, 0, NULL",
        "'NaN', 0, 0, NULL",
        "NULL, NULL, NULL, 'Free text from somewhere'",
    ],
)
def test_the_table_refuses_an_impossible_prediction(calendar, values):
    seen_with_model(calendar)
    with pytest.raises(IntegrityError):
        insert_prediction(calendar, values)


WORKER = (
    "INSERT INTO metadata.live_worker (heartbeat_at, state) VALUES (now(), 'active')"
)


@pytest.mark.parametrize(
    "change",
    [
        "state = 'sleeping'",
        "interval_seconds = 0",
        "error_code = 'could not open /x'",
        "singleton = false",
    ],
)
def test_the_worker_row_is_checked(engine, change):
    run(engine, WORKER)
    with pytest.raises(IntegrityError):
        run(engine, f"UPDATE metadata.live_worker SET {change}")


def test_there_is_one_worker_row(engine):
    run(engine, WORKER)
    with pytest.raises(IntegrityError):
        run(engine, WORKER)


def test_the_registry_admits_no_third_phase(engine):
    in_play(engine)
    with pytest.raises(IntegrityError):
        run(engine, "UPDATE ml.model_versions SET phase = 'half_time'")


def schema(engine):
    found = inspect(engine)
    return (
        {c["name"] for c in found.get_columns("quota_ledger", schema="metadata")},
        set(found.get_table_names(schema="metadata")),
        set(found.get_table_names(schema="silver")),
        set(found.get_table_names(schema="ml")),
    )


def test_migration_0014_goes_down_and_up_keeping_what_was_there(
    engine, database  # noqa: F811
):
    config = database[1]
    run(engine, "TRUNCATE metadata.quota_ledger")
    command.downgrade(config, "0013")
    try:
        columns, metadata, silver, ml = schema(engine)
        assert "purpose" not in columns
        assert not {"live_worker", "live_changes"} & metadata
        assert not {"live_states", "live_observations"} & silver
        assert "live_predictions" not in ml
        run(
            engine,
            "INSERT INTO metadata.quota_ledger (request_id, provider, "
            "account_alias, endpoint, attempted_at) VALUES (gen_random_uuid(), "
            "'synthetic', 'a', 'status', now())",
        )
    finally:
        command.upgrade(config, "head")
    columns, metadata, silver, ml = schema(engine)
    assert "purpose" in columns and {"live_worker", "live_changes"} <= metadata
    assert {"live_states", "live_observations"} <= silver
    assert "live_predictions" in ml
    # A row from before the migration counts as general.
    [old] = rows(engine, "SELECT purpose FROM metadata.quota_ledger")
    assert old["purpose"] == "general"
    run(engine, "TRUNCATE metadata.quota_ledger")


def test_migration_0014_refuses_to_drop_live_history(calendar, database):  # noqa: F811
    see(calendar, 1, live_row())
    with pytest.raises(RuntimeError, match="live"):
        command.downgrade(database[1], "0013")


def test_migration_0014_refuses_to_drop_an_in_play_version(
    engine, database  # noqa: F811
):
    in_play(engine)
    with pytest.raises(RuntimeError, match="in_play"):
        command.downgrade(database[1], "0013")


@pytest.mark.parametrize(
    "response", [[], [live_row(5555, home=80, away=81)]], ids=["empty", "unknown"]
)
def test_a_poll_with_nothing_to_store(calendar, response):
    result = see(calendar, 1, *response)
    assert (result.observations, result.states) == (0, 0)
    assert count(calendar, "metadata.live_changes") == 0


def test_one_sighting_recorded_twice_at_once_is_stored_once(calendar):
    observed_at = NOW + timedelta(minutes=1)
    save(calendar, "fixtures/live", LIVE, [live_row()], observed_at)
    sighting = LiveSighting(
        "api_football", LIVE, observed_at, parse_live([live_row()]).readings
    )
    # Both writers meet after looking for what is stored, if nothing stops them.
    # With the lock the second never gets there, and the first stops waiting.
    both_looked = Barrier(2)

    class Meeting(PostgresLiveStore):
        def _unseen(self, *args):
            found = super()._unseen(*args)
            with suppress(BrokenBarrierError):
                both_looked.wait(timeout=1)
            return found

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(Meeting(calendar).record, sighting) for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]
    assert sorted((r.observations, r.states) for r in results) == [(0, 0), (1, 1)]
    for table in ("silver.live_states", "silver.live_observations"):
        assert count(calendar, table) == 1
    assert count(calendar, "metadata.live_changes") == 1
