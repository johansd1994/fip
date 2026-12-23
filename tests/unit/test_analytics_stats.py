"""Hand-computed toy cases. A missing value is never zero."""

from datetime import date
from math import exp

import pytest

from src.analytics.stats import (
    MIN_DATES,
    block_mean,
    dispersion,
    goal_frequencies,
    per90,
    rate,
)

DAY_1, DAY_2 = date(2024, 1, 6), date(2024, 1, 13)


def test_rate_with_wilson_interval():
    found = rate([True] * 7 + [False] * 3 + [None] * 2)
    assert (found.numerator, found.denominator, found.missing) == (7, 10, 2)
    assert found.value == pytest.approx(0.7)
    assert (found.low, found.high) == pytest.approx((0.3968, 0.8922), abs=1e-4)


def test_rate_without_data_is_unknown_not_zero():
    found = rate([None, None])
    assert (found.denominator, found.missing) == (0, 2)
    assert found.value is None and found.low is None and found.high is None


def test_mean_resamples_whole_match_dates():
    # Two dates: (1, 3) and (5). The resamples can only average 2, 3 or 5.
    days = [(DAY_1, 1), (DAY_2, 5), (DAY_1, 3), (DAY_2, None)]
    found = block_mean(days, min_dates=2)
    assert (found.n, found.missing, found.value) == (3, 1, 3.0)
    assert (found.low, found.high) == (2.0, 5.0)
    assert found == block_mean(sorted(days, key=lambda d: d[0]), min_dates=2)


def test_mean_of_nothing_and_of_one_date_has_no_interval():
    empty = block_mean([(DAY_1, None)])
    assert (empty.n, empty.missing, empty.value, empty.low) == (0, 1, None, None)
    single = block_mean([(DAY_1, 2), (DAY_1, 4)])
    assert (single.value, single.low, single.high) == (3.0, None, None)


def test_too_few_dates_give_a_mean_without_a_misleading_interval():
    def over(dates):
        return block_mean((date(2024, 1, d + 1), 3) for d in range(dates))

    few, enough = over(MIN_DATES - 1), over(MIN_DATES)
    assert (few.value, few.low, few.high) == (3.0, None, None)
    assert (enough.value, enough.low, enough.high) == (3.0, 3.0, 3.0)


def test_per90():
    assert per90(3, 180) == 1.5
    assert per90(0, 90) == 0.0
    assert per90(None, 90) is None
    assert per90(2, None) is None
    assert per90(2, 0) is None
    assert per90(2, -5) is None


def test_dispersion_is_sample_variance_over_mean():
    assert dispersion([0, 1, 1, 2, None]) == pytest.approx(2 / 3)
    assert dispersion([0, 0]) is None  # mean zero
    assert dispersion([1]) is None


def test_observed_against_poisson_frequencies():
    found = goal_frequencies([0, 1, 1, 2, None], cap=3)
    assert [f.goals for f in found] == ["0", "1", "2", "3+"]
    assert [f.observed for f in found] == [1, 2, 1, 0]
    assert [f.observed_share for f in found] == [0.25, 0.5, 0.25, 0.0]
    # Mean 1: exp(-1) for 0 and 1, half of it for 2, the rest in the tail.
    low = exp(-1)
    expected = [low, low, low / 2, 1 - 2.5 * low]
    assert [f.poisson_share for f in found] == pytest.approx(expected)
    assert goal_frequencies([None]) == []
