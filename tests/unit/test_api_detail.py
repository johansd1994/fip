"""Match detail, players and data status over HTTP, with fake ports. Synthetic."""

import json
from datetime import timedelta

import pytest

from football_api import middleware
from src.application.queries.players import PlayerStat
from src.domain.match_detail import SnapshotKind
from tests.fake_queries import NOW, RUN_A, RUN_B, RUN_C, run_row
from tests.unit.test_api import client, error_of, fake  # noqa: F401  (fixtures)

DETAILS = ("injuries", "events", "statistics")


@pytest.mark.parametrize("name", DETAILS)
def test_never_collected_empty_and_available_differ(client, fake, name):  # noqa: F811
    path = f"/api/v1/fixtures/5/{name}"
    body = client.get(path).json()
    assert body["availability"] == "available" and body["items"]
    assert body["fixture_id"] == 5 and body["source"] == ["api_football"]
    assert body["freshness"]["status"] == "closed"
    assert body["freshness"]["observed_at"] == "2025-12-23T09:00:00Z"

    fake.details[SnapshotKind(name)] = ()
    body = client.get(path).json()
    assert body["availability"] == "empty" and body["items"] == []

    del fake.details[SnapshotKind(name)]
    body = client.get(path).json()
    assert body["availability"] == "not_collected" and body["items"] is None
    assert body["source"] == [] and body["freshness"]["status"] == "unknown"


@pytest.mark.parametrize("name", DETAILS)
def test_detail_as_of_and_errors(client, fake, name):  # noqa: F811
    path = f"/api/v1/fixtures/5/{name}"
    body = client.get(path, params={"as_of": "2025-01-01T00:00:00Z"}).json()
    assert body["availability"] == "not_collected"
    assert body["as_of"] == "2025-01-01T00:00:00Z"
    error_of(client.get(f"/api/v1/fixtures/9/{name}"), 404, "not_found")
    for query in ({"as_of": "2025-01-01T00:00:00"}, {"otro": "1"}):
        error_of(client.get(path, params=query), 422, "validation_error")


def test_injuries_and_statistics_items(client, fake):  # noqa: F811
    [injury] = client.get("/api/v1/fixtures/5/injuries").json()["items"]
    assert set(injury) == {"team", "player", "report_kind", "reason"}
    [stat] = client.get("/api/v1/fixtures/5/statistics").json()["items"]
    assert stat["value"] is None and stat["unit"] == "count"


def test_events_pages_follow_one_snapshot(client, fake):  # noqa: F811
    path = "/api/v1/fixtures/5/events"
    seen, cursor = [], None
    for _ in range(5):
        query = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        body = client.get(path, params=query).json()
        seen += [item["sequence"] for item in body["items"]]
        assert body["availability"] == "available"
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert seen == [0, 1, 2]
    assert client.get(path, params={"limit": 3}).json()["next_cursor"] is None

    cursor = client.get(path, params={"limit": 2}).json()["next_cursor"]
    for query in ({"as_of": "2026-01-01T00:00:00Z"}, {}):
        if not query:  # a newer picture replaced the one the cursor walked
            fake.snapshot = type(fake.snapshot)(8, NOW, "api_football")
        found = client.get(path, params=query | {"cursor": cursor})
        error_of(found, 422, "invalid_cursor")
    for query in ({"limit": 0}, {"limit": 101}):
        error_of(client.get(path, params=query), 422, "validation_error")


def test_player_metrics_invent_nothing(client, fake):  # noqa: F811
    body = client.get("/api/v1/players/100/metrics").json()
    assert body["player"]["id"] == 100 and body["availability"] == "available"
    assert body["current_team"]["name"] == "Club Sintético A"
    assert [t["seasons"] for t in body["previous_teams"]] == [["2024"]]
    assert body["matches"] == 3 and body["minutes"] == {"total": 45.0, "n": 2}
    assert body["coverage"] == {"fixtures_collected": 4}
    rating, shots = body["statistics"]
    # Ratings are never added up; unknown is left out of the average, not as zero.
    assert rating["total"] is None and rating["per90"] is None
    assert rating["average"] == {"value": 6.5, "n": 2}
    assert shots["total"] == 7.0 and shots["average"] == {"value": 3.5, "n": 2}
    # Only the match with minutes above zero can give a rate.
    assert shots["per90"] == {"value": 4.0, "n": 1, "minutes": 45.0}


@pytest.mark.parametrize("unit", ["percent", "unknown"])
def test_only_counts_and_flags_are_added_up(client, fake, unit):  # noqa: F811
    fake.player_stats = tuple(PlayerStat(n, "otro", 50.0, unit) for n in (1, 2))
    [found] = client.get("/api/v1/players/100/metrics").json()["statistics"]
    assert found["total"] is None and found["per90"] is None
    assert found["average"] == {"value": 50.0, "n": 2}


def test_player_without_minutes_has_no_rate(client, fake):  # noqa: F811
    fake.player_stats = tuple(r for r in fake.player_stats if r.fixture_id == 2)
    body = client.get("/api/v1/players/100/metrics").json()
    assert body["statistics"][1]["per90"] == {"value": None, "n": 0, "minutes": None}


def test_player_without_data(client, fake):  # noqa: F811
    fake.player_stats = ()
    for collected, state in ((4, "empty"), (0, "not_collected")):
        fake.collected = collected
        body = client.get("/api/v1/players/100/metrics").json()
        assert body["availability"] == state and body["matches"] == 0
        assert body["minutes"] == {"total": None, "n": 0}
        assert body["statistics"] == []
        assert body["freshness"]["status"] == "unknown"
    error_of(client.get("/api/v1/players/9/metrics"), 404, "not_found")
    query = {"from": "2024-02-01T00:00:00Z", "to": "2024-01-01T00:00:00Z"}
    found = client.get("/api/v1/players/100/metrics", params=query)
    error_of(found, 422, "validation_error")


def test_runs_show_only_neutral_codes(client, fake):  # noqa: F811
    fake.runs = [
        run_row(RUN_C, error_code="ProviderContractError"),
        run_row(RUN_B, error_code="could not open /data/x.json?key=abc"),
        run_row(RUN_A, state="running", finished_at=None),
    ]
    body = client.get("/api/v1/data/runs").json()
    codes = [item["error_code"] for item in body["items"]]
    assert codes == ["ProviderContractError", "unrecognized_error", None]
    assert "data/x" not in str(body)
    assert set(body["items"][0]) == {
        "run_id",
        "provider",
        "command",
        "state",
        "started_at",
        "finished_at",
        "request_count",
        "stored_count",
        "error_code",
    }


def test_runs_pages_and_filters(client, fake):  # noqa: F811
    first = client.get("/api/v1/data/runs", params={"limit": 1}).json()
    cursor = first["next_cursor"]
    second = client.get("/api/v1/data/runs", params={"limit": 1, "cursor": cursor})
    assert [i["run_id"] for i in second.json()["items"]] == [RUN_A]
    assert second.json()["next_cursor"] is None
    query = {"state": "failed", "cursor": cursor}
    error_of(client.get("/api/v1/data/runs", params=query), 422, "invalid_cursor")
    error_of(
        client.get("/api/v1/data/runs", params={"state": "otro"}),
        422,
        "validation_error",
    )


def test_coverage_keeps_unknown_apart_from_zero(client, fake):  # noqa: F811
    path = "/api/v1/data/coverage"
    first = client.get(path, params={"limit": 1}).json()
    [item] = first["items"]
    assert item["coverage"]["injuries"] is None
    assert item["coverage"]["events"]["covered"] == 0
    second = client.get(path, params={"limit": 1, "cursor": first["next_cursor"]})
    assert second.json()["next_cursor"] is None and second.json()["items"]
    client.get(path, params={"league_id": 1, "season": "2023"})
    filters = fake.calls[-1][1]
    assert (filters.league_id, filters.season) == (1, "2023")
    query = {"season": "2023", "cursor": first["next_cursor"]}
    error_of(client.get(path, params=query), 422, "invalid_cursor")


def test_quota_states_limits_use_and_day(client, fake):  # noqa: F811
    body = client.get("/api/v1/data/quota").json()
    assert body["provider"] == "api_football"
    assert body["utc_day"] == "2026-01-10" and body["attempted_utc_day"] == 3
    assert (body["daily_limit"], body["per_minute_limit"]) == (90, 8)
    assert body["attempted_last_24h"] == 2 and body["attempted_last_minute"] == 1
    assert body["remaining_last_24h"] == 88 and body["blocked_until"] is None
    assert body["observed"] == {
        "at": "2025-12-23T09:00:00Z",
        "daily_remaining": 97,
        "minute_remaining": 9,
    }
    assert fake.calls[-1] == ("quota_usage", "api_football", "default", NOW)

    fake.usage = type(fake.usage)(95, 95, 0, NOW + timedelta(1), *[None] * 4)
    body = client.get("/api/v1/data/quota").json()
    assert body["remaining_last_24h"] == 0 and body["observed"] is None
    assert body["freshness"]["status"] == "unknown" and body["source"] == []
    assert body["blocked_until"] == "2026-01-11T12:00:00Z"
    query = {"provider": "statsbomb"}
    error_of(client.get("/api/v1/data/quota", params=query), 422, "validation_error")


def test_a_failure_without_our_frames_names_the_library_line(monkeypatch):
    # This file stands for the middleware: no other project frame exists.
    monkeypatch.setattr(middleware, "__file__", __file__)
    with pytest.raises(ValueError) as found:
        json.loads("{secret")
    logged = middleware._our_frames(found.value)
    library, ours = logged.split(" < ")
    assert library.startswith("json/decoder.py:") and "secret" not in logged
    assert ours.startswith("tests/unit/test_api_detail.py:")
    # With a frame of the project further in, the library line is not needed.
    monkeypatch.setattr(middleware, "__file__", "otro.py")
    assert "decoder" not in middleware._our_frames(found.value)
