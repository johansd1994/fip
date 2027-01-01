"""The live reads over a replayed synthetic day, on a test database."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from football_api import dependencies
from football_api.live_hub import LiveHub
from football_api.main import app
from src.adapters.db.live_queries import PostgresLiveQueries
from src.adapters.db.read_engine import create_read_engine
from src.pipelines.live import cli
from tests.integration.test_live_predictions import pre_match, register
from tests.integration.test_live_store import rows, wipe
from tests.integration.test_live_worker import Clock, settings_for
from tests.integration.test_quota_ledger import database  # noqa: F401

pytestmark = pytest.mark.integration

START = datetime(2098, 1, 2, 12, 0, tzinfo=UTC)
# The numbers of the scripted matches, the last two digits of their provider ids.
VAR, RED = 2, 3
ORIGIN = {"origin": "http://localhost:5173"}


def empty(engine):
    wipe(engine)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE metadata.quota_ledger"))


def replay(engine, minutes):
    """The synthetic day up to that minute, predicting each state."""
    clock = Clock(START)
    forecast = []

    def once():
        if forecast:
            return
        if rows(engine, "SELECT 1 FROM silver.current_fixture_revisions"):
            pre_match(engine)
            forecast.append(True)

    clock.hook = once
    register(engine)
    assert (
        cli.main(
            ["replay"],
            settings=settings_for(engine),
            clock=clock,
            sleep=clock.sleep,
            until=START + timedelta(minutes=minutes),
        )
        == 0
    )


@pytest.fixture(scope="module")
def day(database):  # noqa: F811
    """Stopped in the second half: after the sending-off and the taken-back goal."""
    engine = database[0]
    empty(engine)
    replay(engine, 100)
    yield engine
    empty(engine)


@pytest.fixture
def client(day):
    reader = create_read_engine(day.url.render_as_string(hide_password=False))
    queries = PostgresLiveQueries(reader)
    hub = LiveHub(queries.changes_after, poll_seconds=0.05, heartbeat_seconds=0.2)
    app.dependency_overrides[dependencies.get_live_queries] = lambda: queries
    app.dependency_overrides[dependencies.get_live_hub] = lambda: hub
    yield TestClient(app, base_url="http://127.0.0.1")
    app.dependency_overrides.clear()
    reader.dispose()


def board(client):
    response = client.get("/api/v1/live")
    assert response.status_code == 200, response.text
    return response.json()


def of(day, client, number):
    [row] = rows(
        day,
        "SELECT fixture_id FROM silver.fixture_external_ids "
        f"WHERE external_id = '{int(START.strftime('%Y%m%d')) * 100 + number}'",
    )
    [item] = [i for i in board(client)["items"] if i["id"] == row["fixture_id"]]
    return item


def test_the_replayed_day(day, client):
    body = board(client)
    assert body["synthetic"] is True and body["date"] == "2098-01-02"
    assert body["source"] == ["synthetic_replay"]
    # The replay ended: the worker said so.
    assert body["worker"]["state"] == "stopped" and body["stale"] is True
    assert body["quota"]["limit"] == 50 and 0 < body["quota"]["used"] < 50
    assert body["quota"]["remaining"] == 50 - body["quota"]["used"]
    [head] = rows(day, "SELECT max(sequence) AS head FROM metadata.live_changes")
    assert body["last_sequence"] == head["head"]
    assert len(body["items"]) == 8


def test_a_sending_off_is_predicted(day, client):
    item = of(day, client, RED)
    assert item["phase"] == "in_play"
    assert item["live"]["red_cards"] == {"home": 0, "away": 1}
    assert item["live"]["observed_at"] >= item["live"]["changed_at"]
    found = item["prediction"]["probabilities"]
    assert sum(found.values()) == pytest.approx(1)
    assert found["home"] > found["away"] and item["unavailable_reason"] is None


def test_a_taken_back_goal_stays_marked(day, client):
    item = of(day, client, VAR)
    assert item["live"]["corrected"] is True
    history = client.get(f"/api/v1/fixtures/{item['id']}/live?limit=100").json()
    assert history["synthetic"] is True and history["next_cursor"] is None
    numbers = [i["revision_no"] for i in history["items"]]
    assert numbers == list(range(1, len(numbers) + 1))
    assert [i for i in history["items"] if i["corrected"]]
    last = history["items"][-1]
    assert (last["prediction"] is None) != (last["unavailable_reason"] is None)
    assert history["as_of"] == item["live"]["observed_at"]
    first = client.get(f"/api/v1/fixtures/{item['id']}/live?limit=2").json()
    rest = client.get(
        f"/api/v1/fixtures/{item['id']}/live",
        params={"cursor": first["next_cursor"], "limit": 100},
    ).json()
    assert [i["revision_no"] for i in first["items"] + rest["items"]] == numbers


def test_an_unknown_fixture(client):
    assert client.get("/api/v1/fixtures/999999999/live").status_code == 404


def test_a_vanished_match_is_unconfirmed(day, client):
    """Seen by an earlier answer and not by the latest one."""
    item = of(day, client, RED)
    with day.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO bronze.raw_observations (provider, endpoint, "
                "canonical_params, observed_at, sha256, run_id) "
                "SELECT provider, endpoint, canonical_params, "
                "observed_at + interval '1 minute', sha256, run_id "
                "FROM bronze.raw_observations WHERE endpoint = 'fixtures/live' "
                "ORDER BY observed_at DESC LIMIT 1"
            )
        )
    try:
        assert of(day, client, RED)["phase"] == "unconfirmed"
        assert item["phase"] == "in_play"
    finally:
        with day.begin() as connection:
            connection.execute(
                text(
                    "DELETE FROM bronze.raw_observations WHERE observed_at = ("
                    "SELECT max(observed_at) FROM bronze.raw_observations "
                    "WHERE endpoint = 'fixtures/live')"
                )
            )


def test_the_channel_reads_the_changes(day, client):
    head = board(client)["last_sequence"]
    url = "ws://127.0.0.1/api/v1/ws/live"
    with client.websocket_connect(
        f"{url}?last_sequence={head - 3}", headers=ORIGIN
    ) as socket:
        found = [socket.receive_json() for _ in range(3)]
    assert [m["sequence"] for m in found] == [head - 2, head - 1, head]
    assert {m["type"] for m in found} == {"changed"}
    assert {m["change_type"] for m in found} <= {"state", "prediction"}


def test_a_database_that_is_down(monkeypatch):
    broken = create_read_engine("postgresql+psycopg://x:x@127.0.0.1:1/x_test")
    queries = PostgresLiveQueries(broken)
    hub = LiveHub(queries.changes_after, poll_seconds=0.05, heartbeat_seconds=0.2)
    app.dependency_overrides[dependencies.get_live_queries] = lambda: queries
    app.dependency_overrides[dependencies.get_live_hub] = lambda: hub
    try:
        client = TestClient(app, base_url="http://127.0.0.1")
        assert client.get("/api/v1/live").status_code == 503
        with client.websocket_connect(
            "ws://127.0.0.1/api/v1/ws/live?last_sequence=0", headers=ORIGIN
        ) as socket:
            message = socket.receive_json()
        assert message["type"] == "heartbeat"
        assert message["database_available"] is False
    finally:
        app.dependency_overrides.clear()
        broken.dispose()


def test_only_what_follows_is_read(day):
    reader = create_read_engine(day.url.render_as_string(hide_password=False))
    try:
        queries = PostgresLiveQueries(reader)
        head, _ = queries.changes_after(0)
        _, found = queries.changes_after(head - 3)
        assert [c.sequence for c in found] == [head - 2, head - 1, head]
    finally:
        reader.dispose()
