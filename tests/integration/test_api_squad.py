"""Current team and squad on a test database. All data is synthetic."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from football_api import dependencies
from football_api.main import app
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.read_engine import create_read_engine
from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.providers.api_football_details import DETAIL_PARSERS
from src.application.ports import PayloadSource, RawPayload
from src.application.transform import TransformPayloads
from tests.detail_rows import injury, lineup, player_stats, team_players
from tests.fixture_rows import fixture_row
from tests.integration.test_api_detail import get, scalar
from tests.integration.test_gold_metrics import calendar
from tests.integration.test_snapshot_store import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
    detail,
    engine,  # noqa: F401  (fixture: cleaned test database)
    save,
    transform,
)

pytestmark = pytest.mark.integration

TODAY = datetime(2024, 10, 15, tzinfo=UTC)
NEXT_SEASON = datetime(2025, 7, 1, 5, tzinfo=UTC)  # July 1 in Bogota
# id: (home, away, kickoff). 2000 is a European cup match.
LEAGUE = {
    1000: (1, 2, "2024-08-17T14:00:00+00:00"),
    1001: (1, 3, "2024-09-01T14:00:00+00:00"),
    1002: (3, 4, "2024-09-22T12:00:00+00:00"),
    1003: (5, 6, "2024-09-22T18:00:00+00:00"),
}
CUP = {2000: (2, 4, "2024-09-18T19:00:00+00:00")}


def sheet(engine, fixture, *teams, days=0):  # noqa: F811
    """teams are (team, starters, substitutes)."""
    detail(
        engine,
        "lineups",
        *(lineup(*team) for team in teams),
        fixture=fixture,
        days=days,
    )


@pytest.fixture
def matches(engine):  # noqa: F811
    for league, season, rows in (
        (39, 2024, LEAGUE),
        (2, 2024, CUP),
        (39, 2023, {900: (7, 1, "2023-09-01T14:00:00+00:00")}),
    ):
        made = [
            fixture_row(number, home=home, away=away, kickoff=kickoff)
            for number, (home, away, kickoff) in rows.items()
        ]
        calendar(engine, *made, league=league, season=season)
    # 10 moves from 1 to 2 and plays the cup later; 11 never leaves the bench.
    sheet(engine, 900, (7, (10,), ()), (1, (11,), ()))
    sheet(engine, 1000, (1, (10,), (11,)), (2, (20,), ()))
    sheet(engine, 2000, (2, (10,), ()), (4, (40,), ()))
    # 60 is loaned by team 1 to team 3 and comes back.
    sheet(engine, 1001, (1, (60,), ()), (3, (30,), ()))
    # 70 plays twice the same day: the later kickoff wins.
    sheet(engine, 1002, (3, (60, 70), ()), (4, (41,), ()))
    sheet(engine, 1003, (5, (70,), ()), (6, (50,), ()))
    detail(
        engine,
        "players",
        team_players(1, player_stats(10)),
        team_players(2, player_stats(20)),
        fixture=1000,
    )
    detail(
        engine,
        "players",
        team_players(2, player_stats(10, games={"minutes": 30})),
        team_players(4, player_stats(40)),
        fixture=2000,
    )
    # A report at another club, later than every sheet, and a player who only
    # has reports.
    save(
        engine,
        "injuries",
        {"league": 39, "season": 2024},
        [injury(10, fixture=1003, team=5), injury(80, fixture=1000, team=2)],
    )
    transform(engine)
    return engine


@pytest.fixture
def clock():
    return [TODAY]


@pytest.fixture
def client(matches, clock):
    reader = create_read_engine(matches.url.render_as_string(hide_password=False))
    app.dependency_overrides[dependencies.get_engine] = lambda: reader
    app.dependency_overrides[dependencies.get_clock] = lambda: lambda: clock[0]
    yield TestClient(app, base_url="http://127.0.0.1")
    app.dependency_overrides.clear()
    reader.dispose()


def team_id(engine, external):  # noqa: F811
    return scalar(
        engine,
        "SELECT team_id FROM silver.team_external_ids "
        f"WHERE provider = 'api_football' AND external_id = '{int(external)}'",
    )


def listed(client, engine, external):  # noqa: F811
    wanted = scalar(
        engine,
        "SELECT player_id FROM silver.player_external_ids "
        f"WHERE provider = 'api_football' AND external_id = '{int(external)}'",
    )
    items = get(client, "/players", search=f"number{external}")["items"]
    [item] = [item for item in items if item["id"] == wanted]
    return item


def current(item):
    found = item["current_team"]
    return None if found is None else (found["name"], found["last_sheet_at"][:10])


def history(item):
    return [(team["name"], team["seasons"]) for team in item["previous_teams"]]


def squad(client, engine, external):  # noqa: F811
    return get(client, f"/teams/{team_id(engine, external)}/squad")


def members(client, engine, external):  # noqa: F811
    return {p["player"]["name"][-2:] for p in squad(client, engine, external)["items"]}


def test_a_transfer_and_a_later_cup_sheet(client, matches):
    item = listed(client, matches, 10)
    assert current(item) == ("Club 2", "2024-09-18")
    # Club 5 only reported him injured: history, never the current team.
    assert history(item) == [
        ("Club 1", ["2024"]),
        ("Club 5", ["2024"]),
        ("Club 7", ["2023"]),
    ]
    assert item["statistics_matches"] == 2
    detail_of = get(client, f"/players/{item['id']}/metrics", season="2023")
    assert detail_of["current_team"] == item["current_team"]
    assert detail_of["previous_teams"] == item["previous_teams"]


def test_the_bench_counts_and_reports_alone_do_not(client, matches):
    assert current(listed(client, matches, 11)) == ("Club 1", "2024-08-17")
    hurt = listed(client, matches, 80)
    assert hurt["current_team"] is None
    assert history(hurt) == [("Club 2", ["2024"])]


def test_loaned_back_and_two_matches_the_same_day(client, matches):
    loaned = listed(client, matches, 60)
    assert current(loaned) == ("Club 3", "2024-09-22")
    assert history(loaned) == [("Club 1", ["2024"])]
    assert current(listed(client, matches, 70)) == ("Club 5", "2024-09-22")
    # A later sheet with the first club: the earlier loan is the history.
    calendar(
        matches,
        fixture_row(1004, home=1, away=6, kickoff="2024-10-01T14:00:00+00:00"),
        days=1,
        season=2024,
    )
    sheet(matches, 1004, (1, (60,), ()), (6, (50,), ()))
    transform(matches)
    back = listed(client, matches, 60)
    assert current(back) == ("Club 1", "2024-10-01")
    assert history(back) == [("Club 3", ["2024"])]


def test_the_squad_is_who_is_there_now(client, matches):
    assert members(client, matches, 1) == {"11"}  # 10 and 60 left
    assert members(client, matches, 2) == {"10", "20"}
    assert members(client, matches, 3) == {"30", "60"}
    assert members(client, matches, 7) == set()  # last season
    body = squad(client, matches, 2)
    assert body["season"] == "2024" and body["team"]["name"] == "Club 2"
    assert body["source"] == ["api_football"] and body["as_of"]
    assert body["freshness"]["status"] == "closed"
    mine, other = body["items"]
    assert (mine["position"], mine["shirt_number"]) == ("midfielder", 7)
    # Only what he did with this team.
    assert (mine["statistics_matches"], mine["minutes"]) == (1, 30.0)
    assert (other["statistics_matches"], other["minutes"]) == (1, 90.0)
    [bench] = squad(client, matches, 1)["items"]
    assert (bench["statistics_matches"], bench["minutes"]) == (0, None)


def test_position_and_number_come_from_the_latest_sheet_that_says_them(client, matches):
    dates = {1004: "2024-10-01", 1005: "2024-10-05", 1006: "2024-10-09"}
    calendar(
        matches,
        *(
            fixture_row(number, home=8, away=9, kickoff=f"{day}T14:00:00+00:00")
            for number, day in dates.items()
        ),
        days=1,
        season=2024,
    )
    for number in dates:
        sheet(matches, number, (8, (90,), ()), (9, (91,), ()))
    transform(matches)
    # The last one, on the bench, says neither.
    said = {1004: ("G", 1), 1005: ("CF-L", 9), 1006: ("Sub", None)}
    with matches.begin() as connection:
        for number, (position, shirt) in said.items():
            connection.execute(
                text(
                    "UPDATE silver.fixture_lineups SET position = :position, "
                    "shirt_number = :shirt WHERE fixture_id = (SELECT fixture_id "
                    "FROM silver.fixture_external_ids WHERE provider = "
                    "'api_football' AND external_id = :number)"
                ),
                {"position": position, "shirt": shirt, "number": str(number)},
            )
    [player] = squad(client, matches, 8)["items"]
    assert (player["position"], player["shirt_number"]) == ("forward", 9)
    assert player["last_sheet_at"][:10] == "2024-10-09"


def test_only_the_preferred_provider_of_a_match_counts(client, matches):
    for table, column in (("fixture", "fixture_id"), ("team", "team_id")):
        with matches.begin() as connection:
            connection.execute(text(f"""
                INSERT INTO silver.{table}_external_ids
                    (provider, external_id, {column})
                SELECT 'eleven_footy', external_id, {column}
                FROM silver.{table}_external_ids WHERE provider = 'api_football'
                """))
    store = PostgresRawPayloadStore(matches)
    rows = [lineup(5, (10,), ()), lineup(6, (51,), ())]
    store.save(
        store.start_run("eleven_footy", "synthetic"),
        RawPayload(
            "eleven_footy",
            "fixtures/lineups",
            {"fixture": 1003},
            TODAY,
            PayloadSource.LOCAL_IMPORT,
            len(rows),
            rows,
        ),
    )
    TransformPayloads(store, PostgresSnapshotStore(matches), DETAIL_PARSERS).execute(
        "eleven_footy", "synthetic"
    )
    # API-Football has that match, so the other provider's sheet is not read.
    assert (
        scalar(
            matches,
            "SELECT count(*) FROM silver.current_fixture_lineups "
            "WHERE provider = 'eleven_footy'",
        )
        == 2
    )
    assert members(client, matches, 6) == {"50"}
    assert current(listed(client, matches, 10)) == ("Club 2", "2024-09-18")


def test_a_new_season_starts_without_current_teams(client, matches, clock):
    clock[0] = NEXT_SEASON
    item = listed(client, matches, 10)
    assert item["current_team"] is None
    assert [name for name, _ in history(item)] == [
        "Club 1",
        "Club 2",
        "Club 5",
        "Club 7",
    ]
    body = squad(client, matches, 2)
    assert body["season"] == "2025" and body["items"] == []
    assert body["freshness"]["status"] == "unknown"


def test_unknown_team_and_search_without_results(client, matches):
    assert client.get("/api/v1/teams/999999/squad").status_code == 404
    body = get(client, "/players", search="nadie")
    assert body["items"] == [] and body["source"] == []
    whole = get(client, "/players")
    assert len(whole["items"]) == 10 and whole["source"] == ["api_football"]
