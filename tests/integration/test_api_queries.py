"""Read API on a test database. All data is synthetic."""

import base64
import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from football_api import dependencies
from football_api.main import app
from src.adapters.db.fixture_queries import PostgresFixtureQueries
from src.adapters.db.gold_store import refresh_team_match_metrics
from src.adapters.db.read_engine import create_read_engine, snapshot
from src.application.errors import DataUnavailable
from src.application.queries.common import encode_cursor
from src.application.queries.fixtures import FixtureFilters, ListFixtures
from tests.detail_rows import stats
from tests.fixture_rows import fixture_row
from tests.integration.test_gold_metrics import (
    calendar,
    engine,  # noqa: F401  (fixture: cleaned test database)
    statistics,
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)

pytestmark = pytest.mark.integration

LATER = datetime(2027, 1, 1, tzinfo=UTC)
LATE_KICKOFF = "2024-09-01T14:00:00+00:00"
COUNTS = (
    "SELECT (SELECT count(*) FROM silver.fixtures), "
    "(SELECT count(*) FROM silver.teams), "
    "(SELECT count(*) FROM silver.fixture_revisions)"
)


@pytest.fixture
def reader(engine):  # noqa: F811
    found = create_read_engine(engine.url.render_as_string(hide_password=False))
    yield found
    found.dispose()


@pytest.fixture
def client(reader):
    app.dependency_overrides[dependencies.get_engine] = lambda: reader
    yield TestClient(app, base_url="http://127.0.0.1")
    app.dependency_overrides.clear()


@pytest.fixture
def seeded(engine):  # noqa: F811
    """Two leagues and two seasons; five matches share one kickoff."""
    calendar(
        engine,
        # Saved in descending id order, so the id order is not the insert order.
        *[
            fixture_row(n, home=1, away=2, home_name="Atlético Sintético")
            for n in (1004, 1003, 1002, 1001, 1000)
        ],
        fixture_row(1005, home=3, away=4, kickoff=LATE_KICKOFF, fulltime=(0, 0)),
        fixture_row(
            1006,
            home=2,
            away=3,
            kickoff="2024-08-01T14:00:00+00:00",
            status="NS",
            fulltime=(None, None),
        ),
    )
    other = fixture_row(2000, home=30, away=31, home_name="Gemelo", away_name="Gemelo")
    other["league"]["name"] = "League 140"
    calendar(engine, other, league=140, season=2022)
    return engine


def rows(engine, statement):  # noqa: F811
    with engine.connect() as connection:
        return connection.execute(text(statement)).all()


def ids_of(engine, *external):  # noqa: F811
    found = dict(
        rows(engine, "SELECT external_id, fixture_id FROM silver.fixture_external_ids")
    )
    return [found[str(value)] for value in external]


def team_id(engine, external):  # noqa: F811
    return rows(
        engine,
        "SELECT team_id FROM silver.team_external_ids "
        f"WHERE external_id = '{int(external)}'",
    )[0][0]


def league_id(engine, external):  # noqa: F811
    return rows(
        engine,
        "SELECT league_id FROM silver.league_external_ids "
        f"WHERE external_id = '{int(external)}'",
    )[0][0]


def walk(client, path, **query):
    seen, cursor = [], None
    while True:
        page = query | ({"cursor": cursor} if cursor else {})
        response = client.get(path, params=page)
        assert response.status_code == 200, response.text
        seen += response.json()["items"]
        cursor = response.json()["next_cursor"]
        if cursor is None:
            return seen


def test_keyset_visits_every_match_once_with_ties(client, seeded):
    expected = [
        row[0]
        for row in rows(
            seeded,
            "SELECT fixture_id FROM silver.current_fixture_revisions "
            "ORDER BY kickoff_at, fixture_id",
        )
    ]
    for limit in (1, 2, 3, 100):
        found = walk(client, "/api/v1/fixtures", limit=limit)
        assert [item["id"] for item in found] == expected


def test_fixture_filters_combined(client, seeded):
    def found(**query):
        return [item["id"] for item in walk(client, "/api/v1/fixtures", **query)]

    league = league_id(seeded, 39)
    assert found(league_id=league, season="2023", status="NS") == ids_of(seeded, 1006)
    assert found(league_id=league, season="2022") == []
    assert found(season="2022") == ids_of(seeded, 2000)
    assert found(team_id=team_id(seeded, 3), status="FT") == ids_of(seeded, 1005)
    # Both ends are included, whatever the offset they are written in.
    assert found(
        **{"from": "2024-09-01T09:00:00-05:00", "to": "2024-09-01T14:00:00Z"}
    ) == ids_of(seeded, 1005)
    assert found(**{"from": "2024-09-01T14:00:01Z"}) == []


def test_fixture_item_and_freshness(client, seeded):
    body = client.get("/api/v1/fixtures", params={"season": "2023"}).json()
    # An old match still not played: the stored calendar is behind.
    assert body["freshness"]["status"] == "stale"
    assert body["source"] == ["api_football"]
    assert body["as_of"] == body["freshness"]["observed_at"] == "2026-01-10T12:00:00Z"
    first = body["items"][0]
    assert first["score"] is None and first["status"] == "NS"
    closed = client.get("/api/v1/fixtures", params={"season": "2022"}).json()
    assert closed["freshness"]["status"] == "closed"
    empty = client.get("/api/v1/fixtures", params={"season": "1999"}).json()
    assert empty["items"] == [] and empty["as_of"] is None
    assert empty["freshness"]["status"] == "unknown" and empty["source"] == []


def test_as_of_before_and_after_a_correction(client, seeded):
    calendar(seeded, fixture_row(1000, home=1, away=2, fulltime=(4, 4)), days=2)
    [fixture_id] = ids_of(seeded, 1000)

    def detail(**query):
        response = client.get(f"/api/v1/fixtures/{fixture_id}", params=query)
        assert response.status_code == 200
        return response.json()

    current = detail()["revision"]
    assert (current["revision_no"], current["score"]) == (2, {"home": 4, "away": 4})
    assert current["venue"] == {"name": "Ground 500", "city": "Town"}
    old = detail(as_of="2026-01-11T00:00:00Z")["revision"]
    assert (old["revision_no"], old["score"]) == (1, {"home": 2, "away": 1})
    # The instant the correction became available is included.
    assert detail(as_of="2026-01-12T12:00:00Z")["revision"]["revision_no"] == 2
    none = detail(as_of="2026-01-10T11:59:59Z")
    assert none["revision"] is None
    assert none["unavailable_reason"] == "no_revision_as_of"
    assert client.get("/api/v1/fixtures/987654").status_code == 404


def test_leagues_and_coverage(client, seeded):
    both = [stats(team, **{"Total Shots": 10}) for team in (1, 2)]
    statistics(seeded, *both, fixture=1000)
    found = walk(client, "/api/v1/leagues", limit=1)
    assert [item["name"] for item in found] == ["League 140", "League 39"]
    [season] = found[1]["seasons"]
    assert (season["season"], season["fixtures"]) == ("2023", 7)
    assert season["first_kickoff_at"] == "2024-08-01T14:00:00Z"
    assert season["last_kickoff_at"] == LATE_KICKOFF.replace("+00:00", "Z")
    assert season["coverage"]["statistics"] == {
        "covered": 1,
        "total": 7,
        "observed_at": "2026-01-10T12:00:00Z",
        "provider": "api_football",
    }
    unknown = {"injuries", "events", "lineups", "players"}
    assert {name for name, value in season["coverage"].items() if value is None} == (
        unknown
    )
    only = walk(client, "/api/v1/leagues", season="2022")
    assert [(i["name"], i["country"]) for i in only] == [("League 140", "Nowhere")]
    assert len(walk(client, "/api/v1/leagues", provider="api_football")) == 2
    assert walk(client, "/api/v1/leagues", provider="other") == []


def test_last_result_ignores_matches_not_finished(client, seeded):
    later = fixture_row(
        1007,
        home=4,
        away=1,
        kickoff="2025-05-01T14:00:00+00:00",
        status="NS",
        fulltime=(None, None),
    )
    calendar(seeded, later)
    unplayed = fixture_row(3000, home=60, away=61, status="NS", fulltime=(None, None))
    unplayed["league"]["name"] = "League 61"
    calendar(seeded, unplayed, league=61, season=2024)
    found = {
        item["name"]: item["seasons"][0] for item in walk(client, "/api/v1/leagues")
    }
    assert found["League 39"]["last_kickoff_at"] == "2025-05-01T14:00:00Z"
    assert found["League 39"]["last_result_at"] == LATE_KICKOFF.replace("+00:00", "Z")
    assert found["League 61"]["last_result_at"] is None


def test_team_search_and_pagination(client, seeded):
    def names(**query):
        return [item["name"] for item in walk(client, "/api/v1/teams", **query)]

    everyone = walk(client, "/api/v1/teams", limit=1)
    assert [item["name"] for item in everyone] == [
        "Atlético Sintético",
        "Club 2",
        "Club 3",
        "Club 4",
        "Gemelo",
        "Gemelo",
    ]
    assert everyone[4]["id"] < everyone[5]["id"]
    for search in ("atletico", "ATLÉTICO  sint", "Tico"):
        assert names(search=search) == ["Atlético Sintético"]
    for search in ("%", "_", "club_2"):
        assert names(search=search) == []
    assert names(season="2022") == ["Gemelo", "Gemelo"]
    assert names(league_id=league_id(seeded, 39), search="gemelo") == []
    # A former name still finds the team, under its current one.
    calendar(
        seeded,
        fixture_row(1009, home=4, away=3, home_name="Renombrado", kickoff=LATE_KICKOFF),
        days=1,
    )
    assert names(search="club 4") == ["Renombrado"]


def test_team_search_scope_covers_only_the_teams_found(client, seeded):
    def answer(**query):
        return client.get("/api/v1/teams", params=query).json()

    assert answer(search="nobody")["freshness"] == {
        "status": "unknown",
        "observed_at": None,
    }
    assert answer(search="nobody")["source"] == []
    assert answer(search="atletico")["source"] == ["api_football"]
    # A blank search box does not filter.
    assert answer(search="  ") == answer()


def test_team_metrics_with_missing_shots_and_xg(client, seeded):
    statistics(
        seeded,
        stats(1, **{"Total Shots": 10, "expected_goals": "1.25"}),
        stats(2, **{"Total Shots": 0, "expected_goals": None}),
        fixture=1000,
    )
    refresh_team_match_metrics(seeded)
    path = f"/api/v1/teams/{team_id(seeded, 2)}/metrics"
    body = client.get(path).json()
    assert body["coverage"] == {
        "fixtures": 6,
        "with_metrics": 5,  # the match not played has none
        "with_shots": 1,
        "with_xg": 0,
    }
    assert body["kpis"]["shots_avg"] == {"value": 0.0, "n": 1}
    assert body["kpis"]["xg_avg"] == {"value": None, "n": 0}
    assert body["kpis"]["losses"] == 5 and body["kpis"]["points"] == 0
    assert [point["fixture_id"] for point in body["series"]] == ids_of(
        seeded, 1004, 1003, 1002, 1001, 1000
    )  # one kickoff: ordered by id, which followed the insert order
    assert body["series"][0]["opponent"]["name"] == "Atlético Sintético"
    assert body["series"][0]["is_home"] is False
    assert body["freshness"]["status"] == "stale"  # an old match not played
    assert client.get(path, params={"season": "2022"}).json()["series"] == []
    ranged = client.get(path, params={"from": "2024-08-02T00:00:00Z"}).json()
    assert ranged["coverage"]["fixtures"] == 5
    assert client.get("/api/v1/teams/987654/metrics").status_code == 404


def test_metrics_behind_silver_are_stale(client, seeded):
    path = f"/api/v1/teams/{team_id(seeded, 30)}/metrics"
    before = client.get(path).json()
    assert before["series"] == [] and before["freshness"]["status"] == "stale"
    refresh_team_match_metrics(seeded)
    assert client.get(path).json()["freshness"]["status"] == "closed"
    corrected = fixture_row(2000, home=30, away=31, fulltime=(5, 0))
    corrected["league"]["name"] = "League 140"
    calendar(seeded, corrected, league=140, season=2022, days=1)
    assert client.get(path).json()["freshness"]["status"] == "stale"


def test_league_metrics_count_each_match_once(client, seeded):
    statistics(
        seeded,
        stats(1, **{"Total Shots": 10, "expected_goals": "1.25"}),
        stats(2, **{"Total Shots": 4, "expected_goals": "0.75"}),
        fixture=1000,
    )
    # One side only: the match total is unknown.
    statistics(
        seeded,
        stats(1, **{"Total Shots": 7, "expected_goals": "0.50"}),
        fixture=1001,
    )
    calendar(
        seeded,
        fixture_row(
            1007,
            home=1,
            away=4,
            status="AET",
            fulltime=(1, 1),
            extratime=(2, 0),
            goals=(3, 1),
        ),
    )
    refresh_team_match_metrics(seeded)
    path = f"/api/v1/leagues/{league_id(seeded, 39)}/metrics"
    body = client.get(path).json()
    assert body["league"]["name"] == "League 39"
    assert body["coverage"] == {
        "fixtures": 8,
        "with_metrics": 7,  # the match not played has none
        "with_shots": 1,
        "with_xg": 1,
    }
    kpis = body["kpis"]
    counts = ("matches", "home_wins", "draws", "away_wins", "goals")
    # Five 2-1, one 0-0 and one 1-1 at 90 minutes that ended 3-1.
    assert [kpis[name] for name in counts] == [7, 5, 2, 0, 17]
    assert kpis["goals_avg"] == {"value": 17 / 7, "n": 7}
    assert kpis["shots_avg"] == {"value": 14.0, "n": 1}
    assert kpis["xg_avg"] == {"value": 2.0, "n": 1}
    assert body["freshness"]["status"] == "stale"  # an old match not played
    ranged = client.get(path, params={"from": "2024-09-01T14:00:00Z"}).json()
    assert ranged["kpis"]["matches"] == ranged["coverage"]["fixtures"] == 1
    until = client.get(path, params={"to": "2024-08-01T14:00:00Z"}).json()
    assert until["coverage"] == {
        "fixtures": 1,
        "with_metrics": 0,
        "with_shots": 0,
        "with_xg": 0,
    }
    empty = client.get(path, params={"season": "2022"}).json()
    assert empty["kpis"]["matches"] == 0 and empty["kpis"]["goals"] is None
    assert empty["freshness"]["status"] == "unknown" and empty["as_of"] is None
    assert client.get("/api/v1/leagues/987654/metrics").status_code == 404


def test_league_metrics_without_gold_rows_are_stale(client, seeded):
    path = f"/api/v1/leagues/{league_id(seeded, 140)}/metrics"
    before = client.get(path).json()
    assert before["coverage"]["fixtures"] == 1
    assert before["coverage"]["with_metrics"] == 0
    assert before["kpis"]["goals"] is None
    assert before["freshness"]["status"] == "stale"
    refresh_team_match_metrics(seeded)
    assert client.get(path).json()["freshness"]["status"] == "closed"
    # One side only is not a match.
    with seeded.begin() as connection:
        connection.execute(
            text("DELETE FROM gold.team_match_metrics WHERE NOT is_home")
        )
    half = client.get(path).json()
    assert half["kpis"]["matches"] == 0 and half["freshness"]["status"] == "stale"


def test_metrics_follow_the_current_revision(client, seeded):
    refresh_team_match_metrics(seeded)
    league = f"/api/v1/leagues/{league_id(seeded, 140)}/metrics"
    team = f"/api/v1/teams/{team_id(seeded, 30)}/metrics"

    def correct(days, **changes):
        row = fixture_row(2000, home=30, away=31, **changes)
        row["league"]["name"] = "League 140"
        calendar(seeded, row, league=140, season=2022, days=days)
        return [client.get(path).json() for path in (league, team)]

    # Both gold rows exist, but come from the previous revision.
    for body in correct(1, fulltime=(5, 0)):
        assert body["coverage"]["with_metrics"] == 1
        assert body["freshness"]["status"] == "stale"
    # No longer a finished match: its leftover gold rows do not count.
    for body in correct(2, status="ABD"):
        assert body["kpis"]["matches"] == body["coverage"]["with_metrics"] == 0
        assert body["freshness"]["status"] == "closed"


INJECTIONS = (
    "'",
    "' OR '1'='1",
    "x'; DELETE FROM silver.teams; --",
    "\\'; SELECT pg_sleep(9);",
    ":season %(season)s {0}",
)


@pytest.mark.parametrize("value", INJECTIONS)
def test_free_text_is_data(client, seeded, value):
    before = rows(seeded, COUNTS)
    short = value[:10]
    for path, query in (
        ("/api/v1/leagues", {"season": value[:20]}),
        ("/api/v1/leagues", {"provider": value}),
        ("/api/v1/fixtures", {"season": value[:20]}),
        ("/api/v1/fixtures", {"status": short}),
        ("/api/v1/teams", {"season": value[:20]}),
        ("/api/v1/teams", {"search": value}),
    ):
        response = client.get(path, params=query)
        assert response.status_code == 200, response.text
        assert response.json()["items"] == []
    path = f"/api/v1/teams/{team_id(seeded, 1)}/metrics"
    assert client.get(path, params={"season": value[:20]}).json()["series"] == []
    assert rows(seeded, COUNTS) == before


@pytest.mark.parametrize("value", INJECTIONS)
def test_cursor_content_is_data(client, seeded, value):
    before = rows(seeded, COUNTS)
    raw = client.get("/api/v1/teams", params={"cursor": value})
    assert raw.status_code == 422
    for path, kind, filters in (
        ("/api/v1/teams", "teams", {"search": None, "league_id": None, "season": None}),
        ("/api/v1/leagues", "leagues", {"season": None, "provider": None}),
    ):
        cursor = encode_cursor(kind, filters, (value, 1))
        response = client.get(path, params={"cursor": cursor})
        assert response.status_code == 200, response.text
    forged = encode_cursor(
        "fixtures", dict.fromkeys(FIXTURE_FILTERS), ("2024-01-01T00:00:00+00:00", 1)
    )
    content = json.loads(base64.urlsafe_b64decode(forged)) | {"k": [value, 1]}
    cursor = base64.urlsafe_b64encode(json.dumps(content).encode()).decode()
    assert client.get("/api/v1/fixtures", params={"cursor": cursor}).status_code == 422
    assert rows(seeded, COUNTS) == before


FIXTURE_FILTERS = ("start", "end", "league_id", "season", "team_id", "status")


def test_the_scope_covers_the_filtered_matches_not_the_page(seeded, reader):
    use_case = ListFixtures(PostgresFixtureQueries(reader), lambda: LATER)
    first = use_case.execute(FixtureFilters(season="2023"), None, 1)
    second = use_case.execute(FixtureFilters(season="2023"), first.next_cursor, 1)
    assert first.freshness == second.freshness
    assert first.freshness.status == "stale"


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM silver.fixtures",
        "UPDATE silver.teams SET name = 'x'",
        "CREATE TABLE public.intruder (n int)",
    ],
)
def test_reads_cannot_write(seeded, reader, statement):
    before = rows(seeded, COUNTS)
    with pytest.raises(DBAPIError, match="read-only"), snapshot(reader) as connection:
        connection.execute(text(statement))
    assert rows(seeded, COUNTS) == before


def test_one_answer_sees_one_snapshot(seeded, reader):
    with snapshot(reader) as connection:
        count = text("SELECT count(*) FROM silver.fixtures")
        before = connection.execute(count).scalar_one()
        calendar(seeded, fixture_row(1010, home=3, away=4), days=1)
        assert connection.execute(count).scalar_one() == before


def test_slow_statement_is_cancelled(seeded):
    url = seeded.url.render_as_string(hide_password=False)
    slow = create_read_engine(url, statement_timeout_ms=100)
    try:
        with pytest.raises(DataUnavailable), snapshot(slow) as connection:
            connection.execute(text("SELECT pg_sleep(5)"))
    finally:
        slow.dispose()


def test_unreachable_database_is_503_without_details(seeded):
    down = create_read_engine(
        "postgresql+psycopg://fip:synthetic-secret@127.0.0.1:1/absent_test"
    )
    app.dependency_overrides[dependencies.get_engine] = lambda: down
    try:
        client = TestClient(app, base_url="http://127.0.0.1")
        for path in (
            "leagues",
            "fixtures",
            "fixtures/1",
            "teams",
            "teams/1/metrics",
            "leagues/1/metrics",
        ):
            response = client.get(f"/api/v1/{path}")
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "database_unavailable"
            assert "synthetic-secret" not in response.text
            assert "absent_test" not in response.text
    finally:
        app.dependency_overrides.clear()
        down.dispose()
