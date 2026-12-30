"""Player search over HTTP, with fake ports. Synthetic."""

from tests.unit.test_api import client, error_of, fake  # noqa: F401  (fixtures)

PATH = "/api/v1/players"


def test_homonyms_are_told_apart(client, fake):  # noqa: F811
    first, second = client.get(PATH).json()["items"]
    assert first["name"] == second["name"] and first["id"] != second["id"]
    assert first["current_team"] == {
        "id": 10,
        "name": "Club Sintético A",
        "last_sheet_at": "2025-12-23T09:00:00Z",
    }
    before = {"id": 11, "name": "Club Sintético B", "seasons": ["2024"]}
    assert first["previous_teams"] == second["previous_teams"] == [before]
    assert second["current_team"] is None
    assert first["statistics_matches"] == 3 and second["statistics_matches"] == 0
    assert set(first) == {
        "id",
        "name",
        "current_team",
        "previous_teams",
        "statistics_matches",
    }


def test_the_squad_of_the_season_in_progress(client, fake):  # noqa: F811
    body = client.get("/api/v1/teams/10/squad").json()
    assert fake.calls[-1] == ("squad_sheets", 10, "2025")
    assert body["team"]["id"] == 10 and body["season"] == "2025"
    assert body["items"] == [
        {
            "player": {"id": 100, "name": "Jugador Sintético"},
            "position": "goalkeeper",
            "shirt_number": 1,
            "last_sheet_at": "2025-12-23T09:00:00Z",
            "statistics_matches": 3,
            "minutes": 180.0,
        }
    ]
    assert body["source"] == ["api_football"] and body["as_of"]
    assert body["freshness"]["status"] == "closed"
    error_of(client.get("/api/v1/teams/99/squad"), 404, "not_found")
    error_of(client.get("/api/v1/teams/0/squad"), 422, "validation_error")


def test_search_is_normalised_and_blank_does_not_filter(client, fake):  # noqa: F811
    client.get(PATH, params={"search": "  SINTÉTICO   Á "})
    assert fake.calls[-1][:2] == ("list_players", "sintetico a")
    for blank in ("", "   "):
        client.get(PATH, params={"search": blank})
        assert fake.calls[-1][1] is None


def test_refused_parameters(client, fake):  # noqa: F811
    for query in (
        {"team_id": 10},
        {"season": "2023"},
        {"search": "\x00"},
        {"search": "a" * 101},
    ):
        error_of(client.get(PATH, params=query), 422, "validation_error")
    assert fake.calls == []


def test_cursor_belongs_to_its_search(client, fake):  # noqa: F811
    cursor = client.get(PATH, params={"limit": 1}).json()["next_cursor"]
    found = client.get(PATH, params={"cursor": cursor, "search": "otro"})
    error_of(found, 422, "invalid_cursor")
