"""Player search over HTTP, with fake ports. Synthetic."""

from tests.unit.test_api import client, error_of, fake  # noqa: F401  (fixtures)

PATH = "/api/v1/players"


def test_homonyms_are_told_apart(client, fake):  # noqa: F811
    first, second = client.get(PATH).json()["items"]
    assert first["name"] == second["name"] and first["id"] != second["id"]
    assert first["teams"] == [{"id": 10, "name": "Club Sintético A"}]
    assert first["statistics_matches"] == 3 and second["statistics_matches"] == 0
    assert set(first) == {"id", "name", "teams", "statistics_matches"}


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
