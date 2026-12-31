"""What makes a team sheet acceptable, and linking a source known by names."""

import pytest

from src.domain.fixtures import InvalidFixture
from src.domain.sheets import (
    SheetPlayer,
    SourceSheet,
    StoredMatch,
    check_sheet,
    drop_uncollected,
    goals_agree,
    link_by_name,
)


def person(key, team="h"):
    return SheetPlayer(key, team, f"Player {key}", True, None, None, None, True, {})


def sheet(*players, score=(1, 0)):
    return SourceSheet("m1", "h", "a", score, players)


STORED = StoredMatch("FT", 1, 0, None, None)


def rule(found, stored=STORED):
    with pytest.raises(InvalidFixture) as error:
        check_sheet(found, stored)
    return error.value.rule_id


def test_a_consistent_sheet_passes():
    check_sheet(sheet(person("1"), person("2", "a")), STORED)


@pytest.mark.parametrize(
    "players, expected",
    [
        ((person("1"),), "DQ_TEAM"),  # one side only
        ((person("1"), person("2", "a"), person("3", "x")), "DQ_TEAM"),
        ((person("1"), person("1", "a")), "DQ_BOTH_TEAMS"),
        ((person("1"), person("1"), person("2", "a")), "DQ_DUPLICATE"),
    ],
)
def test_rows_that_contradict_the_fixture_are_refused(players, expected):
    assert rule(sheet(*players)) == expected


def test_an_unplayed_match_and_another_score_are_refused():
    both = (person("1"), person("2", "a"))
    unplayed = StoredMatch("NS", None, None, None, None)
    assert rule(sheet(*both), unplayed) == "DQ_UNPLAYED"
    assert rule(sheet(*both, score=(2, 0))) == "DQ_SCORE"
    # The source's score counts extra time.
    check_sheet(sheet(*both, score=(2, 0)), StoredMatch("AET", 1, 0, 1, 0))


def counted(key, team="h", **stats):
    codes = {name.replace("_", "."): value for name, value in stats.items()}
    return SheetPlayer(key, team, key, True, None, None, None, True, codes)


def test_counts_of_a_team_nobody_collected_are_unknown():
    zeros = dict(shots_total=0, fouls_committed=0, fouls_drawn=0)
    blank = counted("1", goals_total=1, cards_yellow=1, offsides=0, **zeros)
    # Some fouls: the collection happened, however few the shots.
    seen = counted("2", "a", **zeros | {"fouls_drawn": 1})
    found = drop_uncollected((blank, seen))
    assert found[0].stats == {"goals.total": 1, "cards.yellow": 1}
    assert found[1] == seen


@pytest.mark.parametrize(
    "home, away, expected",
    [
        ({"goals_total": 1}, {"goals_total": 0}, True),
        ({"goals_total": 0}, {"goals_total": 0, "goals_own": 1}, True),
        ({"goals_total": 0}, {"goals_total": 0}, False),
        ({"goals_total": 1}, {}, None),  # one team without goal data
    ],
)
def test_goals_are_compared_only_where_both_teams_have_them(home, away, expected):
    found = sheet(counted("1", **home), counted("2", "a", **away), score=(1, 0))
    assert goals_agree(found) is expected


def test_names_link_within_a_team_one_to_one_only():
    squads = {
        10: {7: "Ána Perez-Lima", 8: "Bo Dos", 9: "Bo Dos", 4: "Di Cuatro"},
        11: {5: "Cy Tres"},
    }
    unknown = {
        "a": ("Ana Perez Lima", {10}),
        "b": ("Bo Dos", {10}),  # two candidates
        "c": ("Cy Tres", {10}),  # another team
        "d": ("Cy Tres", {11}),  # claimed twice
        "e": ("Cy Tres", {11}),
        "f": ("Di Cuatro", {10}),  # already named by this source
        "g": ("Eli Antes", {10}),  # only in another season
    }

    linked, doubtful = link_by_name(unknown, squads, {4}, {10: {3: "Eli Antes"}})

    assert linked == {"a": 7}
    assert doubtful == {"b": (8, 9), "d": (5,), "e": (5,), "f": (4,), "g": (3,)}


@pytest.mark.parametrize(
    "stopped, kept",
    [
        ({"shots_on": 3, "goals_total": 1}, False),  # two shots nobody stopped
        ({"shots_on": 1, "goals_total": 1}, True),  # nothing to stop
    ],
)
def test_saves_of_zero_are_unknown_when_the_rival_had_shots_to_stop(stopped, kept):
    keeper = counted("1", goals_saves=0, shots_total=1)
    rival = counted("2", "a", shots_total=3, **stopped)
    found = drop_uncollected((keeper, rival))
    assert ("goals.saves" in found[0].stats) is kept


def test_a_team_that_conceded_nothing_of_a_rival_goal_has_unknown_conceded():
    home = counted("1", goals_conceded=0, goals_own=0, shots_total=1)
    away = counted("2", "a", goals_total=1, shots_total=1, goals_conceded=0)
    found = drop_uncollected((home, away))
    assert "goals.conceded" not in found[0].stats
    assert found[1].stats["goals.conceded"] == 0  # the home side did not score


def test_an_own_goal_is_conceded_by_the_team_that_scored_it():
    home = counted("1", goals_conceded=0, goals_own=1, shots_total=1)
    away = counted("2", "a", goals_total=0, shots_total=1, goals_conceded=0)
    found = drop_uncollected((home, away))
    assert "goals.conceded" not in found[0].stats
    assert found[1].stats["goals.conceded"] == 0
