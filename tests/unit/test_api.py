"""Read API with fake ports. All data is synthetic."""

import json
import logging
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from football_api import dependencies
from football_api.main import app, get_readiness
from src.application.errors import DataUnavailable
from src.domain.quota import QuotaPolicy
from tests.fake_queries import NOW, FakeQueries, fixture

SECRET = "postgresql+psycopg://fip:synthetic-secret@10.0.0.1/football"
COLLECTIONS = (
    "/api/v1/leagues",
    "/api/v1/fixtures",
    "/api/v1/teams",
    "/api/v1/models",
    "/api/v1/players",
    "/api/v1/predictions/upcoming",
)
ROUTES = (
    *COLLECTIONS,
    "/api/v1/fixtures/5",
    "/api/v1/fixtures/5/predictions",
    "/api/v1/teams/10/metrics",
    "/api/v1/teams/10/squad",
    "/api/v1/leagues/1/metrics",
    "/api/v1/models/m2-sintetico/metrics",
    "/api/v1/models/m2-sintetico/calibration?split=test",
    "/api/v1/fixtures/5/injuries",
    "/api/v1/fixtures/5/events",
    "/api/v1/fixtures/5/statistics",
    "/api/v1/players/100/metrics",
    "/api/v1/predictions/performance",
    "/api/v1/data/runs",
    "/api/v1/data/coverage",
    "/api/v1/data/quota",
    "/api/v1/jobs/00000000-0000-0000-0000-000000000001",
)
ENVELOPE = {"items", "next_cursor", "as_of", "source", "freshness"}


@pytest.fixture
def fake():
    found = FakeQueries()
    for provider in (
        dependencies.get_league_queries,
        dependencies.get_fixture_queries,
        dependencies.get_team_queries,
        dependencies.get_prediction_queries,
        dependencies.get_upcoming_queries,
        dependencies.get_model_queries,
        dependencies.get_match_queries,
        dependencies.get_player_search_queries,
        dependencies.get_data_queries,
        dependencies.get_job_queue,
        dependencies.get_job_reader,
    ):
        app.dependency_overrides[provider] = lambda: found
    app.dependency_overrides[dependencies.get_clock] = lambda: lambda: NOW
    # Fixed, so no test depends on the budget configured on this machine.
    app.dependency_overrides[dependencies.get_quota_policy] = lambda: QuotaPolicy(90, 8)
    yield found
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1")


def error_of(response, status, code):
    assert response.status_code == status
    body = response.json()["error"]
    assert set(body) == {"code", "message", "request_id", "details"}
    assert body["code"] == code
    assert body["message"]
    assert body["request_id"] == response.headers["x-request-id"]
    return body


@pytest.mark.parametrize("path", COLLECTIONS)
def test_collection_envelope(client, fake, path):
    body = client.get(path).json()
    assert set(body) == ENVELOPE
    assert body["as_of"] == "2025-12-23T09:00:00Z"
    assert body["source"] == ["api_football"]
    assert body["freshness"] == {
        "status": "closed",
        "observed_at": "2025-12-23T09:00:00Z",
    }


@pytest.mark.parametrize("path", COLLECTIONS)
def test_pages_visit_everything_once(client, fake, path):
    seen, cursor = [], None
    for _ in range(10):
        query = {"limit": 1} | ({"cursor": cursor} if cursor else {})
        body = client.get(path, params=query).json()
        seen += [item["id"] for item in body["items"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    everything = [item["id"] for item in client.get(path).json()["items"]]
    assert seen == everything and len(set(seen)) == len(seen) > 1


@pytest.mark.parametrize("path", COLLECTIONS)
def test_a_full_last_page_has_no_cursor(client, fake, path):
    size = len(client.get(path).json()["items"])
    assert client.get(path, params={"limit": size}).json()["next_cursor"] is None
    assert client.get(path, params={"limit": size - 1}).json()["next_cursor"]


@pytest.mark.parametrize("path", COLLECTIONS)
def test_limit_bounds(client, fake, path):
    assert client.get(path).status_code == 200
    assert fake.calls[-1][-1] == 51  # default 50, plus one to see if there is more
    for limit in (1, 100):
        assert client.get(path, params={"limit": limit}).status_code == 200
    for limit in (0, 101, -1, "diez"):
        body = error_of(
            client.get(path, params={"limit": limit}), 422, "validation_error"
        )
        assert body["details"]["fields"][0]["field"] == "query.limit"


@pytest.mark.parametrize("path", COLLECTIONS)
def test_bad_cursor(client, fake, path):
    error_of(client.get(path, params={"cursor": "garbage"}), 422, "invalid_cursor")


def test_cursor_from_other_filters_is_rejected(client, fake):
    cursor = client.get("/api/v1/fixtures?limit=1").json()["next_cursor"]
    assert client.get("/api/v1/fixtures", params={"cursor": cursor}).status_code == 200
    for query in ({"status": "FT"}, {"season": "2023"}):
        response = client.get("/api/v1/fixtures", params=query | {"cursor": cursor})
        error_of(response, 422, "invalid_cursor")
    response = client.get("/api/v1/teams", params={"cursor": cursor})
    error_of(response, 422, "invalid_cursor")


def test_fixture_filters_reach_the_port(client, fake):
    client.get(
        "/api/v1/fixtures?from=2023-08-01T00:00:00Z&to=2023-08-31T19:00:00-05:00"
        "&league_id=1&season=2023&team_id=10&status=FT"
    )
    filters = fake.calls[-1][1]
    assert filters.start == datetime(2023, 8, 1, tzinfo=UTC)
    assert filters.end == datetime(2023, 9, 1, tzinfo=UTC)
    assert (filters.league_id, filters.season, filters.team_id, filters.status) == (
        1,
        "2023",
        10,
        "FT",
    )


@pytest.mark.parametrize(
    "query",
    [
        "from=2023-08-01",
        "from=2023-08-01T00:00:00",
        "from=ayer",
        "from=0001-01-01T00:00:00Z",
        "to=9999-12-31T23:59:59-05:00",
        "from=2023-09-01T00:00:00Z&to=2023-08-01T00:00:00Z",
        "league_id=0",
        "league_id=9223372036854775808",
        "team_id=x",
        "season=%00",
        "status=F%00",
        "season=" + "1" * 30,
        "leagueid=1",
    ],
)
def test_invalid_fixture_query(client, fake, query):
    error_of(client.get(f"/api/v1/fixtures?{query}"), 422, "validation_error")
    assert fake.calls == []


def test_fixture_items(client, fake):
    fake.fixtures = [fixture(1, score=None, status="NS")]
    [item] = client.get("/api/v1/fixtures").json()["items"]
    assert item["score"] is None
    assert item["home"] == {"id": 10, "name": "Club Sintético A"}
    assert item["league"] == {"id": 1, "name": "Liga Sintética"}
    assert item["kickoff_at"] == "2023-08-12T14:00:00Z"
    assert item["observed_at"] == "2025-12-23T09:00:00Z"


def test_fixture_detail(client, fake):
    body = client.get("/api/v1/fixtures/5").json()
    assert body["unavailable_reason"] is None and body["as_of"] is None
    revision = body["revision"]
    assert revision["score"] == {"home": 2, "away": 1}
    assert revision["extra_time"] is None and revision["penalties"] is None
    assert revision["venue"] == {"name": "Estadio Sintético", "city": None}
    assert body["freshness"]["status"] == "closed"
    assert body["source"] == ["api_football"]


def test_fixture_before_anything_was_stored(client, fake):
    response = client.get("/api/v1/fixtures/5?as_of=2024-01-01T00:00:00Z")
    body = response.json()
    assert response.status_code == 200
    assert body["revision"] is None
    assert body["unavailable_reason"] == "no_revision_as_of"
    assert body["as_of"] == "2024-01-01T00:00:00Z"
    assert body["freshness"] == {"status": "unknown", "observed_at": None}
    assert body["source"] == []


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/api/v1/fixtures/999", "not_found"),
        ("/api/v1/teams/999/metrics", "not_found"),
        ("/api/v1/nothing", "not_found"),
        ("/nothing", "not_found"),
    ],
)
def test_not_found(client, fake, path, code):
    error_of(client.get(path), 404, code)


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/fixtures/0",
        "/api/v1/fixtures/abc",
        "/api/v1/fixtures/9223372036854775808",
        "/api/v1/fixtures/5?as_of=2024-01-01",
        "/api/v1/teams/-1/metrics",
        "/api/v1/teams/10/metrics?from=ayer",
        "/api/v1/leagues?season=%00",
        "/api/v1/leagues?provider=" + "a" * 50,
        "/api/v1/teams?search=%00",
        "/api/v1/teams?search=" + "a" * 101,
        "/api/v1/teams?league_id=0",
    ],
)
def test_invalid_input(client, fake, path):
    error_of(client.get(path), 422, "validation_error")


def test_validation_error_does_not_echo_values(client, fake):
    response = client.get("/api/v1/fixtures", params={"team_id": "synthetic-secret"})
    error_of(response, 422, "validation_error")
    assert "synthetic-secret" not in response.text


def test_team_search_is_normalised(client, fake):
    client.get("/api/v1/teams", params={"search": "  SINTÉTICO  A "})
    assert fake.calls[-1][1].search == "sintetico a"
    client.get("/api/v1/teams", params={"search": "   "})
    assert fake.calls[-1][1].search is None


def test_league_coverage_keeps_unknown_as_null(client, fake):
    [item, *_] = client.get("/api/v1/leagues").json()["items"]
    assert item["country"] is None
    [season] = item["seasons"]
    assert season["fixtures"] == 380
    assert season["coverage"]["statistics"] is None
    assert season["coverage"]["events"]["covered"] == 1
    assert season["coverage"]["events"]["total"] == 380


def test_team_metrics(client, fake):
    body = client.get("/api/v1/teams/10/metrics?season=2023").json()
    assert body["team"]["id"] == 10
    assert body["metric_version"] == "team_match_metrics-1"
    kpis = body["kpis"]
    assert (kpis["matches"], kpis["wins"], kpis["draws"], kpis["losses"]) == (
        3,
        1,
        1,
        1,
    )
    assert (kpis["points"], kpis["goals_for"], kpis["goals_against"]) == (4, 3, 4)
    assert kpis["goals_for_avg"] == {"value": 1.0, "n": 3}
    # Averages only over what is known: 10 and 0 shots, one xG.
    assert kpis["shots_avg"] == {"value": 5.0, "n": 2}
    assert kpis["xg_avg"] == {"value": 1.5, "n": 1}
    assert body["coverage"] == {
        "fixtures": 3,
        "with_metrics": 3,
        "with_shots": 2,
        "with_xg": 1,
    }
    assert [p["shots"] for p in body["series"]] == [10.0, None, 0.0]
    assert [p["xg"] for p in body["series"]] == [1.5, None, None]


def test_team_without_matches_has_nulls_not_zeros(client, fake):
    body = client.get("/api/v1/teams/11/metrics").json()
    assert body["series"] == []
    kpis = body["kpis"]
    assert kpis["matches"] == 0
    for name in ("wins", "draws", "losses", "points", "goals_for", "goals_against"):
        assert kpis[name] is None
    for name in ("points_avg", "goals_for_avg", "shots_avg", "xg_avg"):
        assert kpis[name] == {"value": None, "n": 0}
    assert body["freshness"]["status"] == "unknown"
    assert body["as_of"] == "2025-12-23T09:00:00Z"


def test_an_old_open_match_is_stale(client, fake):
    fake.scope = type(fake.scope)(
        3, 1, NOW - timedelta(days=2), NOW - timedelta(days=3), ("api_football",)
    )
    body = client.get("/api/v1/fixtures").json()
    assert body["freshness"]["status"] == "stale"


@pytest.mark.parametrize("path", ROUTES)
def test_database_down(client, fake, path):
    fake.error = DataUnavailable(SECRET)
    response = client.get(path)
    error_of(response, 503, "database_unavailable")
    assert "synthetic-secret" not in response.text


@pytest.mark.parametrize("path", ROUTES)
def test_unexpected_error(client, fake, path, caplog):
    fake.error = RuntimeError(f"boom {SECRET} SELECT * FROM silver.teams")
    with caplog.at_level(logging.INFO):
        response = client.get(path, headers={"origin": "http://localhost:5173"})
    error_of(response, 500, "internal_error")
    for text in (response.text, caplog.text):
        assert "synthetic-secret" not in text and "SELECT" not in text
    assert "RuntimeError" in caplog.text
    assert response.headers["x-request-id"] in caplog.text
    assert "access-control-allow-origin" in response.headers


def test_method_not_allowed(client, fake):
    response = client.post("/api/v1/fixtures")
    error_of(response, 405, "method_not_allowed")
    assert response.headers["allow"] == "GET"


def test_request_id(client, fake):
    given = "abc-123-DEF-456"
    response = client.get("/api/v1/leagues", headers={"x-request-id": given})
    assert response.headers["x-request-id"] == given
    for bad in ("short", "a" * 65, "evil value; drop", "x" * 8 + "_"):
        found = client.get("/api/v1/leagues", headers={"x-request-id": bad})
        assert found.headers["x-request-id"] not in (bad, given)
        assert len(found.headers["x-request-id"]) == 32


def test_request_is_logged(client, fake, caplog):
    with caplog.at_level(logging.INFO, logger="football_api"):
        response = client.get("/api/v1/teams?search=synthetic-secret")
    assert response.headers["x-request-id"] in caplog.text
    assert "/api/v1/teams" in caplog.text and "status=200" in caplog.text
    assert "synthetic-secret" not in caplog.text


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "127.0.0.1:8000", "localhost:5173", "LOCALHOST"]
)
def test_allowed_hosts(client, fake, host):
    assert client.get("/api/v1/leagues", headers={"host": host}).status_code == 200


@pytest.mark.parametrize(
    "host",
    [
        "attacker.example",
        "127.0.0.1.attacker.example",
        "localhost.attacker.example:8000",
        "127.0.0.1:8000@attacker.example",
        "[::1]:8000",
        "",
    ],
)
def test_other_hosts_are_rejected(client, fake, host):
    for path in ("/api/v1/leagues", "/api/v1/health", "/docs", "/openapi.json"):
        error_of(client.get(path, headers={"host": host}), 400, "invalid_host")
    assert fake.calls == []


def test_cors(client, fake):
    allowed = client.get("/api/v1/leagues", headers={"origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = client.get("/api/v1/leagues", headers={"origin": "http://attacker.example"})
    assert "access-control-allow-origin" not in other.headers
    preflight = {"origin": "http://localhost:5173"}
    # POST is for /jobs; the other methods are not offered to any origin.
    for method, status in (("GET", 200), ("POST", 200), ("DELETE", 400)):
        response = client.options(
            "/api/v1/leagues",
            headers=preflight | {"access-control-request-method": method},
        )
        assert response.status_code == status


@pytest.mark.parametrize(
    ("ready", "status", "name"), [(True, 200, "ready"), (False, 503, "unavailable")]
)
def test_health_and_ready_keep_their_bodies(client, ready, status, name):
    class Port:
        def is_ready(self):
            return ready

    app.dependency_overrides[get_readiness] = Port
    try:
        response = client.get("/api/v1/ready")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == status
    assert response.json() == {"status": name, "database": ready}
    assert client.get("/api/v1/health").json() == {"status": "ok", "version": "0.1.0"}


def test_the_engine_is_created_once_and_recreated_after_closing(monkeypatch):
    class Engine:
        disposed = 0

        def dispose(self):
            self.disposed += 1

    created = []

    def create(url):
        created.append(Engine())
        return created[-1]

    monkeypatch.setattr(dependencies, "create_read_engine", create)
    monkeypatch.setattr(dependencies, "_engine", None)
    first = dependencies.get_engine()
    assert dependencies.get_engine() is first and len(created) == 1
    dependencies.close_engine()
    dependencies.close_engine()
    assert first.disposed == 1
    assert dependencies.get_engine() is not first and len(created) == 2
    dependencies.close_engine()


def test_our_frames_are_logged_however_deep_the_library_failed(client, fake, caplog):
    def fail(*arguments):
        # A library failing far below our code, as a database driver does.
        json.dumps([[[[[[[[object()]]]]]]]], indent=1)

    fake.list_leagues = fail
    with caplog.at_level(logging.INFO):
        error_of(client.get("/api/v1/leagues"), 500, "internal_error")
    assert "tests/unit/test_api.py:" in caplog.text
    assert "src/application/queries/leagues.py:" in caplog.text
    assert "encoder.py" not in caplog.text and "serializable" not in caplog.text


@pytest.mark.parametrize(
    ("driver", "logged"),
    [
        (psycopg.errors.QueryCanceled, "driver=QueryCanceled sqlstate=57014"),
        (psycopg.OperationalError, "driver=OperationalError sqlstate=None"),
    ],
)
def test_the_log_tells_a_slow_statement_from_a_lost_server(
    client, fake, caplog, driver, logged
):
    cause = OperationalError(f"SELECT {SECRET}", {}, driver(SECRET))
    fake.error = DataUnavailable()
    fake.error.__cause__ = cause
    with caplog.at_level(logging.INFO):
        response = client.get("/api/v1/leagues")
    error_of(response, 503, "database_unavailable")
    assert logged in caplog.text
    assert "synthetic-secret" not in caplog.text


def test_shutdown_disposes_the_engine(monkeypatch):
    closed = []
    monkeypatch.setattr(dependencies, "close_engine", lambda: closed.append(True))
    with TestClient(app, base_url="http://127.0.0.1"):
        pass
    assert closed == [True]


LEAGUE_METRICS = "/api/v1/leagues/1/metrics"


def test_league_metrics_count_matches_and_known_values(client, fake):
    body = client.get(LEAGUE_METRICS).json()
    assert body["league"] == {"id": 1, "name": "Liga Sintética"}
    assert body["metric_version"] == "team_match_metrics-1"
    assert body["kpis"] == {
        "matches": 3,
        "home_wins": 1,
        "draws": 1,
        "away_wins": 1,
        "goals": 7,
        "goals_avg": {"value": 7 / 3, "n": 3},
        "home_goals_avg": {"value": 1.0, "n": 3},
        "away_goals_avg": {"value": 4 / 3, "n": 3},
        # A recorded zero counts; a missing value does not.
        "shots_avg": {"value": 10.0, "n": 2},
        "xg_avg": {"value": 2.5, "n": 1},
    }
    assert body["coverage"] == {
        "fixtures": 3,
        "with_metrics": 3,
        "with_shots": 2,
        "with_xg": 1,
    }
    assert body["source"] == ["api_football"]
    assert body["freshness"]["status"] == "closed"


def test_league_metrics_without_matches_are_null_never_zero(client, fake):
    body = client.get("/api/v1/leagues/2/metrics").json()
    empty = {"value": None, "n": 0}
    assert body["kpis"] == {
        "matches": 0,
        "home_wins": None,
        "draws": None,
        "away_wins": None,
        "goals": None,
        "goals_avg": empty,
        "home_goals_avg": empty,
        "away_goals_avg": empty,
        "shots_avg": empty,
        "xg_avg": empty,
    }
    assert body["freshness"]["status"] == "unknown"


def test_league_metrics_filters_and_errors(client, fake):
    query = {"season": "2023", "from": "2023-08-01T00:00:00Z"}
    assert client.get(LEAGUE_METRICS, params=query).status_code == 200
    name, league_id, filters = fake.calls[-1]
    assert (name, league_id, filters.season) == ("league_matches", 1, "2023")
    assert filters.start == datetime(2023, 8, 1, tzinfo=UTC)
    error_of(client.get("/api/v1/leagues/999/metrics"), 404, "not_found")
    reversed_range = {"from": "2024-01-02T00:00:00Z", "to": "2024-01-01T00:00:00Z"}
    for bad in ({"team_id": 1}, reversed_range):
        error_of(client.get(LEAGUE_METRICS, params=bad), 422, "validation_error")
