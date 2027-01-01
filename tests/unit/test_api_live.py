"""Live reads and the change channel, with a fake port. All data is synthetic."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from football_api import dependencies
from football_api.live_hub import _QUEUE_LIMIT, Listener, LiveHub
from football_api.main import app
from src.application.errors import DataUnavailable, ResourceNotFound
from src.application.queries.common import Scope
from src.application.queries.fixtures import Ref
from src.application.queries.live import (
    BACKLOG,
    Change,
    InPlay,
    LiveHistory,
    LiveMatchRow,
    LiveSnapshot,
    LiveState,
    Pair,
    QuotaRow,
    WorkerRow,
)
from src.application.queries.upcoming import CountingRows, Outcomes
from src.domain.quota import QuotaPolicy
from tests.fake_queries import stored_upcoming
from tests.unit.test_api import error_of

# 15:00 in Bogota: the day runs from 05:00 UTC to 05:00 UTC of the 11th.
NOW = datetime(2026, 1, 10, 20, 0, tzinfo=UTC)
DAY_START = datetime(2026, 1, 10, 5, 0, tzinfo=UTC)
PREDICTION = InPlay("in_play-sintetico", Outcomes(0.6, 0.3, 0.1), None, NOW)
ORIGIN = "http://localhost:5173"
WS = "/api/v1/ws/live"


def ago(**delta):
    return NOW - timedelta(**delta)


def state(**changes):
    values = {
        "revision_no": 3,
        "status": "2H",
        "minute": 60,
        "added_time": None,
        "score": Pair(1, 0),
        "red_cards": Pair(0, 1),
        "observed_at": ago(minutes=4),
        "corrected": False,
        "minute_regressed": False,
        "prediction": PREDICTION,
    }
    return LiveState(**values | changes)


def match(match_id=1, **changes):
    values = {
        "id": match_id,
        "kickoff_at": ago(hours=1),
        "league": Ref(1, "Liga Sintética"),
        "season": "2025",
        "home": Ref(10, "Club Sintético A"),
        "away": Ref(11, "Club Sintético B"),
        "calendar_status": "NS",
        "calendar_at": ago(hours=12),
        "result": None,
        "state": state(),
        "seen_at": ago(minutes=2),
        "corrected": False,
        "pre_match": None,
    }
    return LiveMatchRow(**values | changes)


def worker(**changes):
    values = {
        "state": "active",
        "heartbeat_at": ago(seconds=20),
        "interval_seconds": 300,
        "next_poll_at": NOW + timedelta(minutes=3),
        "error_code": None,
    }
    return WorkerRow(**values | changes)


class Fake:
    def __init__(self):
        self.matches = [match()]
        self.worker = worker()
        self.synthetic = False
        self.quota = QuotaRow(12, 20, None)
        self.last_poll_at = ago(minutes=2)
        self.windows = []
        self.states = [state(revision_no=n) for n in (1, 2, 3)]
        self.changes = []
        self.head = 0
        self.down = False
        self.reads = 0

    def live(self, window):
        found = window(self.synthetic, self.worker)
        self.windows.append(found)
        return LiveSnapshot(
            self.synthetic,
            self.worker,
            self.quota,
            7,
            self.last_poll_at,
            self.matches,
        )

    def history(self, fixture_id, after, limit):
        if fixture_id != 1:
            raise ResourceNotFound
        rows = [s for s in self.states if s.revision_no > after][:limit]
        scope = Scope(1, 1, NOW - timedelta(hours=1), NOW, ("api_football",))
        return LiveHistory(False, ago(minutes=2), rows, scope)

    def changes_after(self, after):
        self.reads += 1
        if self.down:
            raise DataUnavailable
        head = self.head
        return head, [c for c in self.changes if after < c.sequence <= head]

    def add(self, *sequences):
        for sequence in sequences:
            self.changes.append(Change(sequence, 1, "state"))
            self.head = max(self.head, sequence)


@pytest.fixture
def fake():
    found = Fake()
    hub = LiveHub(found.changes_after, poll_seconds=0.02, heartbeat_seconds=0.2)
    app.dependency_overrides[dependencies.get_live_queries] = lambda: found
    app.dependency_overrides[dependencies.get_live_hub] = lambda: hub
    app.dependency_overrides[dependencies.get_clock] = lambda: lambda: NOW
    app.dependency_overrides[dependencies.get_quota_policy] = lambda: QuotaPolicy(90, 8)
    found.hub = hub
    yield found
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1")


def board(client):
    response = client.get("/api/v1/live")
    assert response.status_code == 200, response.text
    return response.json()


def only(client):
    [item] = board(client)["items"]
    return item


def test_a_match_in_play(client, fake):
    body = board(client)
    assert body["date"] == "2026-01-10" and body["synthetic"] is False
    assert body["stale"] is False and body["last_sequence"] == 7
    assert body["as_of"] == "2026-01-10T19:58:00Z"
    assert body["source"] == ["api_football"]
    assert body["worker"] == {
        "state": "active",
        "alive": True,
        "heartbeat_at": "2026-01-10T19:59:40Z",
        "interval_seconds": 300,
        "next_poll_at": "2026-01-10T20:03:00Z",
        "error_code": None,
    }
    assert body["quota"] == {
        "used": 12,
        "limit": 50,
        "remaining": 38,
        "blocked_until": None,
    }
    [item] = body["items"]
    assert (item["status"], item["phase"], item["stale"]) == ("2H", "in_play", False)
    assert item["live"] == {
        "status": "2H",
        "minute": 60,
        "added_time": None,
        "score": {"home": 1, "away": 0},
        "red_cards": {"home": 0, "away": 1},
        "observed_at": "2026-01-10T19:58:00Z",
        "changed_at": "2026-01-10T19:56:00Z",
        "corrected": False,
        "minute_regressed": False,
    }
    assert item["prediction"]["probabilities"] == {
        "home": 0.6,
        "draw": 0.3,
        "away": 0.1,
    }
    assert item["unavailable_reason"] is None and item["pre_match"] is None


def test_the_day_is_the_one_of_bogota(client, fake):
    board(client)
    window = fake.windows[-1]
    assert window.until == DAY_START + timedelta(days=1)
    # Three and a half hours earlier, for a match that crosses midnight.
    assert window.since == DAY_START - timedelta(hours=3, minutes=30)


def test_only_an_unfinished_match_of_yesterday_stays(client, fake):
    late = DAY_START - timedelta(hours=1)
    fake.matches = [
        match(1, kickoff_at=late, calendar_status="FT", result=Pair(2, 0)),
        match(2, kickoff_at=late),
    ]
    assert [i["id"] for i in board(client)["items"]] == [2]


def test_unknown_stays_null(client, fake):
    unknown = state(
        minute=None, score=None, red_cards=None, prediction=None, status="1H"
    )
    fake.matches = [match(state=unknown)]
    fake.worker = None
    body = board(client)
    assert body["worker"] is None
    item = body["items"][0]
    assert item["live"]["minute"] is None and item["live"]["score"] is None
    assert item["live"]["red_cards"] is None and item["result"] is None
    assert (item["prediction"], item["unavailable_reason"]) == (None, "not_computed")


def test_a_reason_instead_of_probabilities(client, fake):
    withheld = InPlay("in_play-sintetico", None, "minute_90_or_later", NOW)
    fake.matches = [match(state=state(prediction=withheld))]
    item = only(client)
    assert item["prediction"] is None
    assert item["unavailable_reason"] == "minute_90_or_later"


def test_a_match_not_seen_yet(client, fake):
    fake.matches = [
        match(kickoff_at=NOW + timedelta(hours=1), state=None, seen_at=None)
    ]
    item = only(client)
    assert (item["phase"], item["status"], item["live"]) == ("scheduled", "NS", None)
    assert item["unavailable_reason"] == "not_observed" and item["stale"] is False


@pytest.mark.parametrize(
    "changes, phase, status",
    [
        # Vanished from the latest answer: not finished until the close says so.
        ({"seen_at": ago(minutes=9)}, "unconfirmed", "2H"),
        # The close is newer than the last sighting.
        (
            {
                "seen_at": ago(minutes=9),
                "calendar_status": "FT",
                "calendar_at": ago(minutes=1),
                "result": Pair(1, 0),
            },
            "finished",
            "FT",
        ),
        ({"state": state(status="FT")}, "finished", "FT"),
        ({"state": state(status="SUSP")}, "interrupted", "SUSP"),
        (
            {"calendar_status": "PST", "calendar_at": NOW, "state": None},
            "not_played",
            "PST",
        ),
        # Under way for the calendar, and the live worker has not seen it.
        (
            {"calendar_status": "2H", "state": None, "seen_at": None},
            "in_play",
            "2H",
        ),
        (
            {"calendar_status": "INT", "state": None, "seen_at": None},
            "interrupted",
            "INT",
        ),
        (
            {
                "calendar_status": "2H",
                "kickoff_at": ago(hours=4),
                "state": None,
                "seen_at": None,
            },
            "unconfirmed",
            "2H",
        ),
        # Kicked off long ago and never seen.
        (
            {"kickoff_at": ago(hours=4), "state": None, "seen_at": None},
            "unconfirmed",
            "NS",
        ),
    ],
)
def test_phases(client, fake, changes, phase, status):
    fake.matches = [match(**changes)]
    item = only(client)
    assert (item["phase"], item["status"]) == (phase, status)


def test_stale_after_twice_the_interval(client, fake):
    fake.last_poll_at = ago(minutes=10)
    fake.matches = [match(seen_at=ago(minutes=10))]
    assert only(client)["stale"] is False
    fake.last_poll_at = ago(minutes=11)
    fake.matches = [match(seen_at=ago(minutes=11))]
    assert only(client)["stale"] is True and board(client)["stale"] is True


def test_without_interval_the_shortest_one_counts(client, fake):
    fake.worker = worker(interval_seconds=None, state="paused")
    fake.last_poll_at = ago(minutes=11)
    fake.matches = [match(seen_at=ago(minutes=11))]
    assert only(client)["stale"] is True


@pytest.mark.parametrize(
    "changes",
    [{"heartbeat_at": ago(minutes=3)}, {"state": "stopped"}],
)
def test_a_dead_worker_makes_it_stale(client, fake, changes):
    fake.worker = worker(**changes)
    body = board(client)
    assert body["worker"]["alive"] is False and body["stale"] is True
    assert body["items"][0]["stale"] is True


def test_a_replay_is_judged_by_its_own_clock(client, fake):
    simulated = datetime(2027, 3, 2, 13, 0, tzinfo=UTC)
    fake.synthetic = True
    fake.worker = worker(heartbeat_at=simulated)
    fake.last_poll_at = simulated - timedelta(minutes=2)
    fake.matches = [
        match(
            kickoff_at=simulated - timedelta(hours=1),
            seen_at=simulated - timedelta(minutes=2),
        )
    ]
    body = board(client)
    assert body["synthetic"] is True and body["source"] == ["synthetic_replay"]
    assert body["date"] == "2027-03-02" and body["stale"] is False
    assert body["worker"]["alive"] is True


def test_the_pre_match_prediction_is_there_to_compare(client, fake):
    fake.matches = [match(pre_match=CountingRows(stored_upcoming(), None))]
    found = only(client)["pre_match"]
    assert found["champion"]["model_version"] == "m1-sintetico"


def test_no_undeclared_parameter(client, fake):
    error_of(client.get("/api/v1/live?date=2026-01-01"), 422, "validation_error")


def test_history_pages(client, fake):
    body = client.get("/api/v1/fixtures/1/live", params={"limit": 2}).json()
    assert body["fixture_id"] == 1 and body["synthetic"] is False
    assert [i["revision_no"] for i in body["items"]] == [1, 2]
    assert body["as_of"] == "2026-01-10T19:58:00Z"
    first = body["items"][0]
    assert first["observed_at"] == "2026-01-10T19:56:00Z"
    assert first["prediction"]["model_version"] == "in_play-sintetico"
    rest = client.get(
        "/api/v1/fixtures/1/live", params={"cursor": body["next_cursor"]}
    ).json()
    assert [i["revision_no"] for i in rest["items"]] == [3]
    assert rest["next_cursor"] is None


def test_history_errors(client, fake):
    cursor = client.get("/api/v1/fixtures/1/live?limit=1").json()["next_cursor"]
    error_of(client.get("/api/v1/fixtures/2/live"), 404, "not_found")
    other = client.get("/api/v1/fixtures/2/live", params={"cursor": cursor})
    error_of(other, 422, "invalid_cursor")


# The change channel.


def connect(client, query="", origin=ORIGIN, host=None):
    headers = {"origin": origin} if origin else {}
    if host:
        headers["host"] = host
    # The test client takes the Host of a WebSocket from the URL.
    return client.websocket_connect(f"ws://127.0.0.1{WS}{query}", headers=headers)


def next_of(socket, kind):
    for _ in range(50):
        message = socket.receive_json()
        if message["type"] == kind:
            return message
    raise AssertionError(f"no {kind}")


def test_changes_after_the_last_sequence(client, fake):
    fake.add(1, 2, 3)
    with connect(client, "?last_sequence=2") as socket:
        assert socket.receive_json() == {
            "type": "changed",
            "sequence": 3,
            "fixture_id": 1,
            "change_type": "state",
        }
        fake.add(4)
        assert next_of(socket, "changed")["sequence"] == 4
        assert next_of(socket, "heartbeat") == {
            "type": "heartbeat",
            "last_sequence": 4,
            "database_available": True,
        }


@pytest.mark.parametrize(
    "query, sequences",
    [
        ("", (1, 2)),  # nothing to resume from
        ("?last_sequence=abc", (1, 2)),
        ("?last_sequence=-1", (1, 2)),
        ("?last_sequence=9", (1, 2)),  # ahead of the database
        ("?last_sequence=0", (1, 3)),  # a number is missing
        ("?last_sequence=0", range(1, BACKLOG + 2)),  # too old
    ],
)
def test_reset(client, fake, query, sequences):
    fake.add(*sequences)
    with connect(client, query) as socket:
        assert socket.receive_json() == {"type": "reset", "last_sequence": fake.head}
        fake.add(fake.head + 1)
        assert next_of(socket, "changed")["sequence"] == fake.head


def test_a_gap_while_connected_resets(client, fake):
    fake.add(1)
    with connect(client, "?last_sequence=1") as socket:
        next_of(socket, "heartbeat")
        fake.add(3)
        assert next_of(socket, "reset")["last_sequence"] == 3


def test_a_database_cut_keeps_the_channel(client, fake):
    fake.down = True
    with connect(client, "?last_sequence=0") as socket:
        assert next_of(socket, "heartbeat")["database_available"] is False
        fake.down = False
        fake.add(1)
        assert next_of(socket, "changed")["sequence"] == 1


def test_incoming_messages_are_ignored_and_bounded(client, fake):
    with connect(client, "?last_sequence=0") as socket:
        socket.send_text("cualquier cosa")
        next_of(socket, "heartbeat")
        socket.send_text("x" * 2000)
        with pytest.raises(WebSocketDisconnect) as closed:
            for _ in range(50):
                socket.receive_json()
        assert closed.value.code == 1009


@pytest.mark.parametrize(
    "origin, host",
    [
        (None, None),
        ("http://malicioso.example", None),
        ("http://localhost:5173.malicioso.example", None),
        (ORIGIN, "malicioso.example"),
    ],
)
def test_a_foreign_page_is_refused_before_accepting(client, fake, origin, host):
    with pytest.raises(WebSocketDisconnect) as closed:
        with connect(client, origin=origin, host=host):
            pass
    assert closed.value.code == 1008
    assert fake.reads == 0


def test_there_is_a_maximum_of_connections(fake):
    fake.hub.max_clients = 1
    with TestClient(app, base_url="http://127.0.0.1") as client:
        with connect(client, "?last_sequence=0") as first:
            with connect(client, "?last_sequence=0") as second:
                with pytest.raises(WebSocketDisconnect) as closed:
                    second.receive_json()
                assert closed.value.code == 1013
            next_of(first, "heartbeat")
        with connect(client, "?last_sequence=0") as third:
            next_of(third, "heartbeat")


def test_the_database_is_read_only_while_somebody_listens(fake):
    with TestClient(app, base_url="http://127.0.0.1") as client:
        with connect(client, "?last_sequence=0") as socket:
            next_of(socket, "heartbeat")
        assert fake.hub.idle()
        reads = fake.reads
        client.get("/api/v1/health")
        assert fake.reads == reads


def test_shutting_down_closes_every_listener(fake):
    async def scenario():
        listener = fake.hub.join(0)
        await fake.hub.close()
        return await listener.messages.get(), fake.hub.idle()

    assert asyncio.run(scenario()) == (None, True)


def test_a_listener_that_stops_reading_is_told_to_read_again():
    async def scenario():
        listener = Listener(7)
        for number in range(_QUEUE_LIMIT + 1):
            listener.put({"type": "changed", "sequence": number})
        return listener.messages.qsize(), await listener.messages.get()

    assert asyncio.run(scenario()) == (1, {"type": "reset", "last_sequence": 7})
