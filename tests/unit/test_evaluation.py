"""Metrics, calibration and the decision rule. All values are synthetic."""

from datetime import date, timedelta
from math import log, sqrt

import numpy as np
import pytest

from src.analytics.stats import MIN_DATES, Mean, block_mean
from src.ml.evaluation.bootstrap import date_mean
from src.ml.evaluation.calibration import apply_temperature, fit_temperature
from src.ml.evaluation.decision import decide
from src.ml.evaluation.metrics import (
    brier,
    log_loss,
    poisson_deviance,
    reliability,
)


def test_log_loss_and_brier_by_hand():
    p = (0.5, 0.3, 0.2)
    assert log_loss(p, 0) == pytest.approx(log(2))
    assert log_loss(p, 2) == pytest.approx(-log(0.2))
    assert brier(p, 0) == pytest.approx(0.25 + 0.09 + 0.04)
    assert brier((1, 0, 0), 0) == 0
    assert np.isfinite(log_loss((1, 0, 0), 1))


def test_poisson_deviance_by_hand():
    assert poisson_deviance(2, 1.0) == pytest.approx(2 * (2 * log(2) - 1))
    assert poisson_deviance(0, 1.5) == pytest.approx(3.0)
    assert poisson_deviance(3, 3.0) == pytest.approx(0)


def test_reliability_counts_every_probability_once():
    found = reliability([0.05, 0.15, 0.15, 1.0], [False, True, False, True])
    assert [(b.low, b.n) for b in found] == [(0.0, 1), (0.1, 2), (0.9, 1)]
    assert found[1].predicted == pytest.approx(0.15)
    assert found[1].observed == 0.5


def test_temperature_one_leaves_probabilities_as_they_are():
    p = np.array([[0.5, 0.3, 0.2]])
    assert apply_temperature(p, 1.0) == pytest.approx(p)
    soft = apply_temperature(p, 2.0)
    root = np.array([sqrt(0.5), sqrt(0.3), sqrt(0.2)])
    assert soft[0] == pytest.approx(root / root.sum())


def test_temperature_softens_overconfidence_and_keeps_honest_forecasts():
    generator = np.random.default_rng(3)
    true = generator.dirichlet((4, 3, 3), 4000)
    outcomes = np.array([generator.choice(3, p=p) for p in true])
    assert fit_temperature(true, outcomes) == pytest.approx(1, abs=0.1)
    sharp = apply_temperature(true, 0.5)
    assert fit_temperature(sharp, outcomes) == pytest.approx(2, abs=0.2)
    assert fit_temperature(np.empty((0, 3)), np.empty(0, dtype=int)) == 1.0


def mean(value, low=None, high=None):
    return Mean(100, 0, value, low, high)


def run(losses, differences):
    order = ["m0", "m1", "m2"]
    return decide(order, losses, lambda candidate, current: differences[candidate])


def test_a_conclusive_improvement_replaces_the_current_choice():
    found = run(
        {"m0": 1.1, "m1": 1.0, "m2": 0.9},
        {"m1": mean(-0.1, -0.15, -0.05), "m2": mean(-0.1, -0.2, -0.01)},
    )
    assert found.choice == "m2"
    assert [(s.candidate, s.current, s.replaced) for s in found.steps] == [
        ("m1", "m0", True),
        ("m2", "m1", True),
    ]


def test_better_but_inconclusive_keeps_the_simpler_model():
    found = run(
        {"m0": 1.1, "m1": 1.0, "m2": 0.9},
        {"m1": mean(-0.1, -0.25, 0.01), "m2": mean(-0.2, -0.3, -0.1)},
    )
    assert found.choice == "m2"
    # m2 is then compared with m0, the last one chosen.
    assert [(s.candidate, s.current) for s in found.steps] == [
        ("m1", "m0"),
        ("m2", "m0"),
    ]
    assert not found.steps[0].replaced


@pytest.mark.parametrize(
    "difference",
    [mean(0.0, 0.0, 0.0), mean(-0.1), mean(-0.1, -0.2, 0.0)],
    ids=["tie", "no-interval", "interval-touches-zero"],
)
def test_ties_and_missing_intervals_keep_the_simpler_model(difference):
    found = run(
        {"m0": 1.0, "m1": 1.0 + (difference.value or 0), "m2": 1.5},
        {"m1": difference, "m2": mean(0.5, 0.4, 0.6)},
    )
    assert found.choice == "m0"
    assert len(found.steps) == 2


def test_the_paired_bootstrap_resamples_dates_of_the_difference():
    days = [date(2023, 9, 1) + timedelta(days=d) for d in range(20)]
    noise = np.random.default_rng(1).normal(1, 1, len(days))
    current = list(zip(days, noise, strict=True))
    paired = date_mean((day, (value - 0.01) - value) for day, value in current)
    # Unpaired intervals overlap widely; the difference is exactly constant.
    assert paired.low == pytest.approx(-0.01) and paired.high == pytest.approx(-0.01)
    alone = date_mean(current)
    assert alone.high - alone.low > 0.3
    # The same point estimate and a similar interval as the S03 bootstrap.
    reference = block_mean(current)
    assert alone.value == pytest.approx(reference.value)
    assert alone.low == pytest.approx(reference.low, abs=0.1)
    assert alone.high == pytest.approx(reference.high, abs=0.1)
    assert date_mean(current) == alone
    few = date_mean(current[: MIN_DATES - 1])
    assert few.value is not None and few.low is None
