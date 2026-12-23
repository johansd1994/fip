"""Injury and match detail parsing. All data is synthetic."""

from decimal import Decimal

import pytest

from src.adapters.providers.api_football_details import (
    ApiFootballEventParser,
    ApiFootballInjuryParser,
    ApiFootballLineupParser,
    ApiFootballPlayerParser,
    ApiFootballStatisticsParser,
)
from src.domain.players import is_abbreviated
from tests.detail_rows import (
    event,
    injury,
    lineup,
    player_stats,
    stats,
    team_players,
)

INJURY_PARAMS = {"league": 39, "season": 2024}
PARAMS = {"fixture": 1000}


def parse(parser, *rows, params=PARAMS):
    return parser.parse(list(rows), params, len(rows))


def rules(items):
    return [item.rule_id for item in items]


def by_code(batch):
    return {row.stat_code: (row.value, row.unit) for row in batch.rows}


def test_two_reasons_for_one_player_are_two_rows():
    batch = parse(
        ApiFootballInjuryParser(),
        injury(reason="Knee"),
        injury(reason="Suspended", kind="Questionable"),
        params=INJURY_PARAMS,
    )
    assert [(r.row_no, r.report_kind, r.reason) for r in batch.rows] == [
        (0, "Missing Fixture", "Knee"),
        (1, "Questionable", "Suspended"),
    ]
    assert batch.rows[0].fixture_external_id == "1000"
    assert batch.rows[0].player.external_id == "10"


@pytest.mark.parametrize(
    "row,rule",
    [
        (injury(league=140), "DQ01"),
        (injury(player=None), "DQ01"),
        (injury(player=0), "DQ03"),
        (injury(reason=None), "DQ01"),
        ("text", "DQ03"),
    ],
)
def test_invalid_injury_rows(row, rule):
    batch = parse(ApiFootballInjuryParser(), injury(), row, params=INJURY_PARAMS)
    assert len(batch.rows) == 1 and rules(batch.rejected) == [rule]
    assert batch.rejected[0].row_index == 1 and batch.row_count == 2


def test_substitutions_and_goals_give_the_related_player_a_role():
    batch = parse(
        ApiFootballEventParser(),
        event(10, kind="subst", detail="Substitution 1", assist=11, extra=2),
        event(12, assist=13),
        event(14, kind="Card", detail="Yellow Card"),
    )
    roles = [(r.related and r.related.external_id, r.related_role) for r in batch.rows]
    assert roles == [("11", "player_in"), ("13", "assist"), (None, None)]
    assert (batch.rows[0].elapsed, batch.rows[0].extra) == (10, 2)
    assert batch.rows[2].extra is None


def test_unknown_event_type_and_missing_player():
    batch = parse(ApiFootballEventParser(), event(None, kind="Dance"))
    [row] = batch.rows
    assert row.player is None and rules(batch.warnings) == ["DQ_CODE"]


@pytest.mark.parametrize(
    "row,rule",
    [
        (event(elapsed=-1), "DQ02"),
        (event(elapsed=None), "DQ01"),
        (event(extra="2"), "DQ03"),
        (event() | {"assist": {"id": 5, "name": None}}, "DQ01"),
    ],
)
def test_invalid_events(row, rule):
    assert rules(parse(ApiFootballEventParser(), row).rejected) == [rule]


def test_an_empty_event_list_is_a_valid_snapshot():
    batch = parse(ApiFootballEventParser())
    assert (batch.rows, batch.rejected, batch.row_count) == ((), (), 0)


def test_team_statistics_keep_units_nulls_and_zero():
    batch = parse(
        ApiFootballStatisticsParser(),
        stats(
            1,
            **{
                "Ball Possession": "58%",
                "Passes %": "0%",
                "expected_goals": "1.84",
                "Red Cards": None,
                "Fouls": 0,
                "goals_prevented": "-0.5",
                "Moon Phase": 3,
            },
        ),
    )
    assert by_code(batch) == {
        "ball_possession": (Decimal("58"), "percent"),
        "passes_pct": (Decimal("0"), "percent"),
        "expected_goals": (Decimal("1.84"), "goals"),
        "red_cards": (None, "count"),
        "fouls": (Decimal("0"), "count"),
        "moon_phase": (Decimal("3"), "unknown"),
    }
    assert rules(batch.warnings) == ["DQ_CODE"] and batch.rejected == ()


@pytest.mark.parametrize(
    "name,value,rule",
    [
        ("Ball Possession", "lots", "DQ03"),
        ("Ball Possession", "58", "DQ03"),
        ("Ball Possession", "101%", "DQ02"),
        ("expected_goals", "nan", "DQ03"),
        ("Fouls", -1, "DQ02"),
        ("Fouls", True, "DQ03"),
        ("Fouls", "5%", "DQ03"),
    ],
)
def test_unparseable_values_are_rejected_one_by_one(name, value, rule):
    batch = parse(
        ApiFootballStatisticsParser(), stats(1, **{name: value, "Offsides": 2})
    )
    assert rules(batch.rejected) == [rule]
    assert [r.stat_code for r in batch.rows] == ["offsides"]
    assert batch.row_count == 2


def test_lineups_flatten_starters_and_substitutes():
    batch = parse(ApiFootballLineupParser(), lineup(1), lineup(2, (20,), (21,)))
    assert [(r.player.external_id, r.is_starter, r.grid) for r in batch.rows] == [
        ("10", True, "1:1"),
        ("11", False, None),
        ("20", True, "1:1"),
        ("21", False, None),
    ]
    assert {r.formation for r in batch.rows} == {"4-3-3"}


def test_a_player_listed_twice_is_rejected_once():
    batch = parse(ApiFootballLineupParser(), lineup(1, (10,), (10,)))
    assert len(batch.rows) == 1 and rules(batch.rejected) == ["DQ01"]


def test_player_statistics_are_long_and_accuracy_is_a_count():
    batch = parse(
        ApiFootballPlayerParser(),
        team_players(1, player_stats(10, offsides=None, moon={"phase": 1})),
    )
    found = by_code(batch)
    assert found["passes.accurate"] == (Decimal("25"), "count")
    assert found["games.rating"] == (Decimal("7"), "rating")
    assert found["games.minutes"] == (Decimal("90"), "minutes")
    assert found["passes.key"] == (None, "count")
    assert found["offsides"] == (None, "count")
    assert found["games.captain"] == (Decimal("0"), "flag")
    assert "games.position" not in found and "games.number" not in found
    assert found["moon.phase"] == (Decimal("1"), "unknown")
    assert rules(batch.warnings) == ["DQ_CODE"]


@pytest.mark.parametrize(
    "parser",
    [
        ApiFootballStatisticsParser(),
        ApiFootballLineupParser(),
        ApiFootballPlayerParser(),
        ApiFootballInjuryParser(),
    ],
)
def test_an_empty_or_miscounted_envelope_is_rejected(parser):
    for response, results in (([], 0), ([{}], 2), ({}, 0)):
        batch = parser.parse(response, INJURY_PARAMS | PARAMS, results)
        assert batch.rows == () and rules(batch.rejected) == ["DQ03"]
        assert batch.rejected[0].row_index is None and batch.row_count == 1


def test_initials_mark_a_name_as_abbreviated():
    assert is_abbreviated("J. Doe") and is_abbreviated("Jean-P. Doe")
    assert is_abbreviated("João P. Doe")
    assert not is_abbreviated("John Doe") and not is_abbreviated("Doe Jr.")


def empty_team(kind, team):
    entry = {"team": {"id": team}}
    if kind == "statistics":
        return entry | {"statistics": []}
    if kind == "lineups":
        return entry | {"formation": None, "startXI": [], "substitutes": []}
    return entry | {"players": []}


EMPTY_KINDS = [
    ("statistics", ApiFootballStatisticsParser(), stats(1, Fouls=1)),
    ("lineups", ApiFootballLineupParser(), lineup(1)),
    ("players", ApiFootballPlayerParser(), team_players(1)),
]


@pytest.mark.parametrize("kind,parser,full", EMPTY_KINDS)
def test_empty_inner_lists_reject_every_team(kind, parser, full):
    batch = parse(parser, empty_team(kind, 1), empty_team(kind, 2))
    assert batch.rows == () and rules(batch.rejected) == ["DQ03", "DQ03"]
    assert batch.row_count == 2


@pytest.mark.parametrize("kind,parser,full", EMPTY_KINDS)
def test_one_empty_team_is_rejected_and_the_other_kept(kind, parser, full):
    batch = parse(parser, full, empty_team(kind, 2))
    assert batch.rows and {r.team_external_id for r in batch.rows} == {"1"}
    assert rules(batch.rejected) == ["DQ03"]
    assert batch.rejected[0].row_index == len(batch.rows)


def test_a_lineup_without_substitutes_is_valid():
    batch = parse(ApiFootballLineupParser(), lineup(1, (10,), ()))
    assert len(batch.rows) == 1 and batch.rejected == ()


@pytest.mark.parametrize("value", ["High", "", "n/a%", -1, "150%", [1]])
def test_an_unknown_code_with_an_unreadable_value_is_stored_as_null(value):
    batch = parse(ApiFootballStatisticsParser(), stats(1, **{"Moon Phase": value}))
    assert by_code(batch) == {"moon_phase": (None, "unknown")}
    assert rules(batch.warnings) == ["DQ_CODE"] and batch.rejected == ()


def test_an_unknown_player_code_with_text_is_stored_as_null():
    batch = parse(
        ApiFootballPlayerParser(),
        team_players(1, player_stats(10, moon={"phase": "waxing"})),
    )
    assert by_code(batch)["moon.phase"] == (None, "unknown")
    assert rules(batch.warnings) == ["DQ_CODE"] and batch.rejected == ()
