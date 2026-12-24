"""Poisson score matrices and the Dixon-Coles adjustment, hand computed."""

from math import exp

import numpy as np
import pytest

from src.ml.baselines.score_matrix import (
    clip_rho,
    outcome_probabilities,
    rho_bounds,
    score_matrix,
)


def poisson(mean, goals):
    value = exp(-mean)
    for k in range(1, goals + 1):
        value *= mean / k
    return value


def test_independent_cells_are_the_product_of_the_marginals():
    matrix, omitted = score_matrix(1.5, 1.0)
    assert matrix[2, 1] == pytest.approx(poisson(1.5, 2) * poisson(1.0, 1))
    assert matrix[0, 0] == pytest.approx(exp(-2.5))
    assert 0 <= omitted < 1e-6
    assert matrix.sum() + omitted == pytest.approx(1, abs=1e-12)


def test_the_dixon_coles_cells():
    lh, la, rho = 1.4, 1.1, -0.1
    plain, _ = score_matrix(lh, la)
    adjusted, omitted = score_matrix(lh, la, rho)
    assert adjusted[0, 0] == pytest.approx(plain[0, 0] * (1 - lh * la * rho))
    assert adjusted[0, 1] == pytest.approx(plain[0, 1] * (1 + lh * rho))
    assert adjusted[1, 0] == pytest.approx(plain[1, 0] * (1 + la * rho))
    assert adjusted[1, 1] == pytest.approx(plain[1, 1] * (1 - rho))
    assert adjusted[2, 2] == plain[2, 2]
    # The adjustment moves mass between four cells and creates none.
    assert adjusted.sum() + omitted == pytest.approx(1, abs=1e-12)


@pytest.mark.parametrize("lh", [0.01, 1.3, 8.0])
@pytest.mark.parametrize("la", [0.01, 0.9, 8.0])
@pytest.mark.parametrize("rho", [-1.0, -0.1, 0.0, 0.1, 1.0])
def test_extreme_intensities_stay_coherent(lh, la, rho):
    used = clip_rho(rho, lh, la)
    matrix, omitted = score_matrix(lh, la, used)
    assert np.isfinite(matrix).all() and (matrix > 0).all()
    assert 0 <= omitted < 1e-6
    probabilities = outcome_probabilities(matrix)
    assert all(p >= 0 for p in probabilities)
    assert abs(sum(probabilities) - 1) < 1e-9


def test_outcomes_are_the_normalised_triangles():
    matrix = np.array([[0.1, 0.2], [0.3, 0.3]])  # rows are home goals
    assert outcome_probabilities(matrix) == pytest.approx(
        (0.3 / 0.9, 0.4 / 0.9, 0.2 / 0.9)
    )


def test_rho_bounds_keep_the_four_cells_positive():
    low, high = rho_bounds(2.0, 1.0)
    assert (low, high) == pytest.approx((-0.5, 0.5))
    assert clip_rho(0.1, 2.0, 1.0) == 0.1
    assert low < clip_rho(-3, 2.0, 1.0) < low + 1e-3
    assert high - 1e-3 < clip_rho(3, 2.0, 1.0) < high
