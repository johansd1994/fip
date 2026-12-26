"""Match detail, players and data status on a test database. All data is synthetic."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from football_api import dependencies
from football_api.main import app
from src.adapters.db.read_engine import create_read_engine
from tests.detail_rows import event, injury, player_stats, stats, team_players
from tests.integration.test_snapshot_store import (
    NOW,
    database,  # noqa: F401  (fixture: guarded, migrated test database)
    detail,
    engine,  # noqa: F401  (fixture: cleaned test database)
    injuries,
    season,  # noqa: F401  (fixture: matches 1000 and 1001)
    transform,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def client(season):  # noqa: F811
    reader = create_read_engine(season.url.render_as_string(hide_password=False))
    app.dependency_overrides[dependencies.get_engine] = lambda: reader
    app.dependency_overrides[dependencies.get_clock] = lambda: lambda: NOW
    yield TestClient(app, base_url="http://127.0.0.1")
    app.dependency_overrides.clear()
    reader.dispose()


def get(client, path, **query):
    response = client.get(f"/api/v1{path}", params=query)
    assert response.status_code == 200, response.text
    return response.json()


def scalar(engine, statement):  # noqa: F811
    with engine.connect() as connection:
        return connection.execute(text(statement)).scalar_one()


def fixture_id(engine, external):  # noqa: F811
    return scalar(
        engine,
        "SELECT fixture_id FROM silver.fixture_external_ids "
        f"WHERE external_id = '{int(external)}'",
    )


def player_id(engine, external):  # noqa: F811
    return scalar(
        engine,
        "SELECT player_id FROM silver.player_external_ids "
        f"WHERE external_id = '{int(external)}'",
    )


def at(days):
    return (NOW + timedelta(days=days)).isoformat()


def availability(client, fixture, name, **query):
    body = get(client, f"/fixtures/{fixture}/{name}", **query)
    return body["availability"], body["items"]


def test_injuries_are_collected_per_season(client, season):  # noqa: F811
    covered, other = fixture_id(season, 1000), fixture_id(season, 1001)
    assert availability(client, covered, "injuries") == ("not_collected", None)
    injuries(season, injury(11, team=2, reason="Illness"), injury(10), days=1)
    transform(season)
    state, items = availability(client, covered, "injuries")
    assert state == "available"
    # Home team first.
    assert [(i["team"]["name"], i["reason"]) for i in items] == [
        ("Club 1", "Knee"),
        ("Club 2", "Illness"),
    ]
    assert availability(client, other, "injuries") == ("empty", [])
    state = availability(client, covered, "injuries", as_of=at(0))
    assert state == ("not_collected", None)
    # Season-scoped rows must not show up as the other details.
    assert availability(client, covered, "events") == ("not_collected", None)


def test_events_follow_as_of_and_retraction(client, season):  # noqa: F811
    fixture = fixture_id(season, 1000)
    path = f"/fixtures/{fixture}/events"
    goal = event(10, assist=11)
    card = event(12, team=2, kind="Card", detail="Yellow Card", elapsed=50)
    detail(season, "events", goal, card, days=1)
    transform(season)
    first = get(client, path, limit=1)
    assert [i["type"] for i in first["items"]] == ["Goal"]
    assert first["items"][0]["related_role"] == "assist"
    assert first["items"][0]["related_player"]["name"] == "Player Number11"
    second = get(client, path, limit=1, cursor=first["next_cursor"])
    assert [i["type"] for i in second["items"]] == ["Card"]
    assert second["next_cursor"] is None

    detail(season, "events", card, days=3)
    transform(season)
    assert [i["type"] for i in get(client, path)["items"]] == ["Card"]
    assert len(get(client, path, as_of=at(2))["items"]) == 2
    stale = client.get(
        f"/api/v1{path}", params={"limit": 1, "cursor": first["next_cursor"]}
    )
    assert stale.status_code == 422

    detail(season, "events", days=4)
    transform(season)
    assert availability(client, fixture, "events") == ("empty", [])


def test_statistics_keep_unknown_values(client, season):  # noqa: F811
    fixture = fixture_id(season, 1000)
    values = {"Red Cards": None, "Ball Possession": "55%"}
    detail(season, "statistics", stats(2, **values), stats(1, **values))
    transform(season)
    state, items = availability(client, fixture, "statistics")
    assert state == "available"
    assert [(i["team"]["name"], i["code"], i["value"], i["unit"]) for i in items] == [
        ("Club 1", "ball_possession", 55.0, "percent"),
        ("Club 1", "red_cards", None, "count"),
        ("Club 2", "ball_possession", 55.0, "percent"),
        ("Club 2", "red_cards", None, "count"),
    ]
    other = fixture_id(season, 1001)
    assert availability(client, other, "statistics") == ("not_collected", None)


def test_player_metrics(client, season):  # noqa: F811
    injuries(season, injury(30, fixture=1001, team=3))
    home = team_players(1, player_stats(10), player_stats(11, games={"minutes": None}))
    detail(season, "players", home, team_players(2, player_stats(20)))
    transform(season)

    body = get(client, f"/players/{player_id(season, 10)}/metrics")
    assert body["availability"] == "available" and body["matches"] == 1
    assert body["minutes"] == {"total": 90.0, "n": 1}
    assert body["source"] == ["api_football"]
    found = {s["code"]: s for s in body["statistics"]}
    assert found["passes.total"]["per90"] == {"value": 30.0, "n": 1, "minutes": 90.0}
    assert found["passes.key"]["total"] is None
    assert found["passes.key"]["average"] == {"value": None, "n": 0}

    unknown = get(client, f"/players/{player_id(season, 11)}/metrics")
    assert unknown["minutes"] == {"total": None, "n": 0}
    absent = f"/players/{player_id(season, 30)}/metrics"
    assert get(client, absent)["availability"] == "empty"
    assert get(client, absent, season="2023")["availability"] == "not_collected"
    later = {"from": "2025-01-01T00:00:00Z"}
    assert get(client, absent, **later)["availability"] == "not_collected"


def walk(client, path, **query):
    seen, cursor = [], None
    while True:
        body = get(client, path, **query, **({"cursor": cursor} if cursor else {}))
        seen += body["items"]
        cursor = body["next_cursor"]
        if cursor is None:
            return seen


def test_runs_are_walked_latest_first(client, season):  # noqa: F811
    with season.begin() as connection:
        connection.execute(text("""
            INSERT INTO metadata.ingestion_runs
            (run_id, provider, command, state, started_at, error_code)
            SELECT gen_random_uuid(), 'api_football', 'synthetic', 'failed',
                '2026-01-09T00:00:00Z', 'secret path /x?key=1'
            FROM generate_series(1, 3)
            """))
    with season.connect() as connection:
        expected = connection.execute(
            text(
                "SELECT run_id::text FROM metadata.ingestion_runs "
                "ORDER BY started_at DESC, run_id DESC"
            )
        ).scalars()
        expected = list(expected)
    assert [r["run_id"] for r in walk(client, "/data/runs", limit=1)] == expected
    failed = walk(client, "/data/runs", state="failed", limit=2)
    assert [r["error_code"] for r in failed] == ["unrecognized_error"] * 3
    assert get(client, "/data/runs", provider="otro")["items"] == []


def test_coverage_per_season(client, season):  # noqa: F811
    injuries(season, injury(10))
    transform(season)
    [row] = walk(client, "/data/coverage", limit=1)
    assert row["fixtures"] == 2 and row["coverage"]["events"] is None
    assert row["coverage"]["injuries"]["covered"] == 1
    assert get(client, "/data/coverage", season="1999")["items"] == []


def test_quota_comes_from_the_ledger(client, season):  # noqa: F811
    with season.begin() as connection:
        connection.execute(text("TRUNCATE metadata.quota_ledger"))
        # NOW is 12:00: 13 hours earlier is yesterday, yet inside 24 hours.
        for account, ago, remaining, blocked in (
            ("default", timedelta(seconds=30), None, None),
            ("default", timedelta(hours=1), 40, timedelta(hours=2)),
            ("default", timedelta(hours=13), 70, None),
            ("default", timedelta(hours=25), 80, None),
            ("otra", timedelta(hours=1), 1, None),
        ):
            connection.execute(
                text(
                    "INSERT INTO metadata.quota_ledger (request_id, provider, "
                    "account_alias, endpoint, attempted_at, daily_remaining, "
                    "blocked_until) VALUES (gen_random_uuid(), 'api_football', "
                    ":account, 'status', :at, :remaining, :blocked)"
                ),
                {
                    "account": account,
                    "at": NOW - ago,
                    "remaining": remaining,
                    "blocked": NOW + blocked if blocked else None,
                },
            )
    body = get(client, "/data/quota")
    assert body["attempted_utc_day"] == 2
    assert body["attempted_last_24h"] == 3 and body["attempted_last_minute"] == 1
    assert body["observed"]["daily_remaining"] == 40
    assert body["blocked_until"] == "2026-01-10T14:00:00Z"
    with season.begin() as connection:
        connection.execute(text("TRUNCATE metadata.quota_ledger"))
    assert get(client, "/data/quota")["observed"] is None


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("predictions RENAME TO renamed", "renamed RENAME TO predictions"),
        ("predictions RENAME cutoff_at TO c", "predictions RENAME c TO cutoff_at"),
    ],
)
def test_a_database_behind_the_code_is_503(client, season, before, after):  # noqa: F811
    path = f"/api/v1/fixtures/{fixture_id(season, 1000)}/predictions"
    with season.begin() as connection:
        connection.execute(text(f"ALTER TABLE ml.{before}"))
    try:
        response = client.get(path)
    finally:
        with season.begin() as connection:
            connection.execute(text(f"ALTER TABLE ml.{after}"))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "database_unavailable"
