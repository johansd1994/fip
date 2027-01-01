"""From a live state to the in-play forecast, or why there is none."""

import pytest

from src.domain.fixtures import Score
from src.domain.in_play import InPlayParams, forecast
from src.domain.live import LiveContent
from src.domain.live_prediction import live_forecast

PARAMS = InPlayParams(
    [(90 - t) / 90 for t in range(91)],
    {"short1": 0.5, "long1": 1.5, "short2": 0.25, "long2": 2.0},
)
EXPECTED = (1.6, 1.1)


def state(status="2H", elapsed=60, score=(1, 0), reds=(0, 0)):
    return LiveContent(status, elapsed, None, Score(*score), reds)


def found(content, regressed=False, expected=EXPECTED, cup=False):
    return live_forecast(PARAMS, content, regressed, expected, cup=cup)


@pytest.mark.parametrize(
    ("status", "elapsed", "minute"),
    [
        ("1H", 10, 10),
        ("1H", 47, 45),  # the profile counts added time within 45
        ("HT", 45, 45),
        ("HT", None, 45),
        ("2H", 45, 46),
        ("2H", 60, 60),
    ],
)
def test_the_minute_follows_the_period(status, elapsed, minute):
    wanted = forecast(PARAMS, EXPECTED, minute, Score(1, 0), (0, 1))
    assert found(state(status, elapsed, reds=(0, 1))) == wanted
    assert wanted.probabilities is not None


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"content": state("NS", None)}, "status_not_in_play"),
        ({"content": state("FT", 90)}, "status_not_in_play"),
        ({"content": state("SUSP", 30)}, "status_not_in_play"),
        ({"content": state("ET", 100)}, "status_not_in_play"),
        ({"content": state("2H", 90)}, "minute_90_or_later"),
        ({"content": state("2H", None)}, "unknown_minute"),
        ({"content": state("1H", None)}, "unknown_minute"),
        ({"content": state(score=(None, None))}, "unknown_score"),
        ({"content": state(reds=None)}, "unknown_cards"),
        ({"content": state(), "regressed": True}, "minute_regressed"),
        ({"content": state(), "expected": None}, "no_pre_match_forecast"),
        ({"content": state(), "cup": True}, "cup_match"),
    ],
)
def test_there_is_no_forecast_without_what_it_needs(changes, reason):
    result = found(**changes)
    assert (result.probabilities, result.reason) == (None, reason)
