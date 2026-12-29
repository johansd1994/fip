"""What makes a team sheet acceptable."""

import pytest

from src.domain.fixtures import InvalidFixture
from src.domain.sheets import (
    SheetPlayer,
    SourceSheet,
    StoredMatch,
    check_sheet,
    drop_uncollected,
    goals_agree,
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
