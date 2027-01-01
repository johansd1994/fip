"""In-play forecast: pure model. Invented parameters only."""

from math import exp

import pytest

from src.domain.fixtures import Score
from src.domain.in_play import Goals, InPlayParams, MatchTimeline, forecast

# Goals spread evenly over 90 minutes.
PARAMS = InPlayParams(
    remaining=tuple(1 - t / 90 for t in range(91)),
    factors={"short1": 0.5, "long1": 1.5, "short2": 0.3, "long2": 2.0},
)
EXPECTED = (1.5, 1.2)


def run(minute=0, score=(0, 0), sent_off=(0, 0), expected=EXPECTED):
    return forecast(PARAMS, expected, minute, Score(*score), sent_off)


def probabilities(**state):
    found = run(**state)
    assert found.reason is None
    assert sum(found.probabilities) == pytest.approx(1)
    return found.probabilities


def test_by_hand_only_one_side_can_still_score():
    # 45 minutes left: the home side expects 1.0 * 0.5 goals, the away side none.
    home, draw, away = probabilities(minute=45, score=(0, 1), expected=(1.0, 0.0))
    none, one = exp(-0.5), 0.5 * exp(-0.5)
    assert (home, draw, away) == pytest.approx((1 - none - one, one, none))


def test_goals_already_scored_are_kept():
    home, draw, away = probabilities(minute=89, score=(5, 0))
    assert home > 0.999999 and away == pytest.approx(0, abs=1e-9)


def test_more_time_or_goals_move_the_right_way():
    assert probabilities(minute=75, score=(1, 0))[0] > probabilities(score=(1, 0))[0]
    assert probabilities(score=(1, 0))[0] > probabilities()[0]


@pytest.mark.parametrize("sent_off", [(1, 0), (2, 0), (2, 1), (3, 1)])
def test_the_short_side_loses_probability(sent_off):
    assert probabilities(sent_off=sent_off)[0] < probabilities()[0]
    mirrored = probabilities(sent_off=sent_off[::-1])
    assert mirrored[0] > probabilities()[0]


def test_equal_numbers_change_nothing_and_two_or_more_share_a_factor():
    assert probabilities(sent_off=(1, 1)) == probabilities()
    assert probabilities(sent_off=(3, 0)) == probabilities(sent_off=(2, 0))


def test_factors_by_hand():
    found = probabilities(minute=45, sent_off=(1, 0), expected=(1.0, 0.0))
    assert found[1] == pytest.approx(exp(-1.0 * 0.5 * 0.5))


@pytest.mark.parametrize(
    "state, reason",
    [
        ({"expected": None}, "no_pre_match_forecast"),
        ({"minute": None}, "unknown_minute"),
        ({"minute": 90}, "minute_90_or_later"),
        ({"minute": 97}, "minute_90_or_later"),
        ({"score": (None, None)}, "unknown_score"),
        ({"sent_off": None}, "unknown_cards"),
    ],
)
def test_unknown_is_refused_with_its_reason_never_taken_as_zero(state, reason):
    found = run(**state)
    assert found.probabilities is None and found.reason == reason


@pytest.mark.parametrize("state", [{"minute": -1}, {"sent_off": (-1, 0)}])
def test_impossible_values_are_errors(state):
    with pytest.raises(ValueError):
        run(**state)


def test_a_cut_knows_the_events_of_its_minute_and_before():
    match = MatchTimeline(
        match_id=1,
        season=2000,
        league="PL",
        home=901,
        away=902,
        goals=((10, 0), (45, 1), (80, 0)),
        sendings_off=((45, 1),),
    )
    assert match.state(9) == (Goals(0, 0), (0, 0))
    assert match.state(10) == (Goals(1, 0), (0, 0))
    assert match.state(45) == (Goals(1, 1), (0, 1))
    assert match.final == Goals(2, 1)
