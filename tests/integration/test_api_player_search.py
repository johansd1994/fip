"""Player search on a test database. All data is synthetic."""

import pytest
from sqlalchemy import text

from src.domain.fixtures import normalise_name
from tests.detail_rows import injury, lineup, player_stats, team_players
from tests.fixture_rows import fixture_row
from tests.integration.test_api_detail import (
    client,  # noqa: F401  (fixture: API on the test database)
    get,
    player_id,
    walk,
)
from tests.integration.test_gold_metrics import calendar
from tests.integration.test_snapshot_store import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
    detail,
    engine,  # noqa: F401  (fixture: cleaned test database)
    injuries,
    season,  # noqa: F401  (fixture: matches 1000 and 1001)
    transform,
)

pytestmark = pytest.mark.integration

# Invented names that exercise every part of the comparison key.
NAMES = {
    10: "Zoë  Ñandú-Prueba",
    11: "Groß Ejemplo",
    12: "FIctício Ægir",
    13: "İnventado Šimulación",
    14: "Øde Sintético",
    20: "Homónimo Inventado",
    21: "Homónimo Inventado",
    30: "100% Nombre_Raro",
}


@pytest.fixture
def players(season):  # noqa: F811
    injuries(season, injury(30, fixture=1001, team=3, name=NAMES[30]))
    home = team_players(1, *[_named(n) for n in (10, 11, 12, 13, 14, 20)])
    away = team_players(2, _named(21))
    detail(season, "players", home, away)
    # 40 is only in a line-up: a team, and no statistics.
    detail(season, "lineups", lineup(1, (40,), ()), lineup(2, (41,), ()))
    transform(season)
    return season


def _named(number):
    row = player_stats(number)
    row["player"]["name"] = NAMES[number]
    return row


def found(client, search=None, **query):  # noqa: F811
    if search is not None:
        query["search"] = search
    return walk(client, "/players", **query)


def teams(item):
    # The matches are of 2024 and the clock is of 2025/26: history only.
    assert item["current_team"] is None
    return [(team["name"], team["seasons"]) for team in item["previous_teams"]]


def names(client, search):  # noqa: F811
    return [item["name"] for item in found(client, search)]


@pytest.mark.parametrize(
    "search",
    [
        "zoe nandu-prueba",
        "  ZOË     ÑANDÚ ",
        "gross",
        "GROẞ",
        "ficticio",
        "æg",
        "inventado simulacion",
        "i̇nventado",
        "øde",
        "ode",
        "100%",
        "_raro",
        "%",
        "_",
        "nadie",
        "' OR '1'='1",
        "%' --",
        "\\",
    ],
)
def test_search_means_what_normalise_name_means(client, players, search):  # noqa: F811
    wanted = normalise_name(search)
    expected = sorted(n for n in NAMES.values() if wanted in normalise_name(n))
    stored = [n for n in names(client, search) if n in NAMES.values()]
    assert sorted(stored) == expected
    if wanted in ("zoe nandu-prueba", "gross", "ficticio", "100%"):
        assert expected, "the case must not pass by finding nothing"


def test_injection_leaves_the_tables(client, players):  # noqa: F811
    assert names(client, "x'; DROP TABLE silver.players; --") == []
    with players.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM silver.players")).scalar()


def test_pages_visit_everyone_once_in_order(client, players):  # noqa: F811
    everyone = found(client)
    keys = [(normalise_name(i["name"]), i["id"]) for i in everyone]
    assert keys == sorted(keys) and len(set(keys)) == len(keys) == 10
    for limit in (1, 2, 4):
        assert found(client, limit=limit) == everyone


def test_homonyms_teams_and_collected_matches(client, players):  # noqa: F811
    first, second = found(client, "homonimo")
    assert first["id"] == player_id(players, 20) < second["id"]
    assert teams(first) == [("Club 1", ["2024"])]
    assert teams(second) == [("Club 2", ["2024"])]
    assert first["statistics_matches"] == second["statistics_matches"] == 1
    # Known only from an injury report: a team, and no statistics to open.
    [hurt] = found(client, "nombre_raro")
    assert hurt["statistics_matches"] == 0
    assert teams(hurt) == [("Club 3", ["2024"])]
    [bench] = found(client, "number40")
    assert bench["statistics_matches"] == 0
    assert teams(bench) == [("Club 1", ["2024"])]
    detail_of = get(client, f"/players/{hurt['id']}/metrics")
    assert detail_of["matches"] == 0 and detail_of["availability"] == "empty"


def test_the_count_is_that_of_the_detail(client, players):  # noqa: F811
    detail(
        players,
        "players",
        team_players(3, _named(10)),
        team_players(4, _named(21)),
        fixture=1001,
        days=1,
    )
    transform(players)
    [counted] = found(client, "zoe nandu")
    assert counted["statistics_matches"] == 2
    for item in found(client):
        body = get(client, f"/players/{item['id']}/metrics")
        assert item["statistics_matches"] == body["matches"]


def test_meta_and_no_results(client, players):  # noqa: F811
    body = get(client, "/players", search="homonimo")
    assert body["source"] == ["api_football"] and body["as_of"]
    assert body["freshness"]["status"] != "unknown"
    empty = get(client, "/players", search="nadie")
    assert empty["items"] == [] and empty["next_cursor"] is None
    assert empty["as_of"] is None and empty["freshness"]["status"] == "unknown"


def test_meta_describes_everyone_found_not_the_page(client, players):  # noqa: F811
    # The first player is only in match 1001; the later revision is of 1000.
    calendar(players, fixture_row(fulltime=(4, 0)), days=5, season=2024)
    whole = get(client, "/players")
    first = get(client, "/players", limit=1)
    assert first["next_cursor"]
    for key in ("as_of", "source", "freshness"):
        assert first[key] == whole[key]


def test_a_rename_that_only_changes_accents_keeps_one_row(
    client, players  # noqa: F811
):
    later = player_stats(20)
    later["player"]["name"] = "Homonimo Inventado"  # same normalised name
    detail(
        players,
        "players",
        team_players(3, later),
        team_players(4, _named(21)),
        fixture=1001,
        days=2,
    )
    transform(players)
    renamed, other = found(client, "homónimo")
    assert [renamed["name"], other["name"]] == ["Homonimo Inventado", NAMES[21]]
    assert renamed["id"] == player_id(players, 20)
    assert len(found(client)) == 10


def test_an_earlier_name_still_finds_the_player(client, players):  # noqa: F811
    later = player_stats(10)
    later["player"]["name"] = "Renombrada Inventada"
    detail(
        players,
        "players",
        team_players(3, later),
        team_players(4, _named(21)),
        fixture=1001,
        days=2,
    )
    transform(players)
    [item] = found(client, "zoe nandu")
    assert item["name"] == "Renombrada Inventada"
    assert item["id"] == player_id(players, 10)
