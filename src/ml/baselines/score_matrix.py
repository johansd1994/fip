"""Joint score probabilities from two intensities, with an explicit tail.

matrix[h, a] is the chance of h home and a away goals. The Dixon-Coles rho moves
mass between the four lowest scores and keeps both marginals Poisson.
"""

import numpy as np
from scipy.special import gammaln, pdtrc

TAIL = 1e-6
RHO_MARGIN = 0.999  # keeps the four cells strictly positive


def rho_bounds(home: float, away: float) -> tuple[float, float]:
    return max(-1 / home, -1 / away), min(1 / (home * away), 1.0)


def clip_rho(rho: float, home: float, away: float) -> float:
    low, high = rho_bounds(home, away)
    return min(max(rho, low * RHO_MARGIN), high * RHO_MARGIN)


def score_matrix(
    home: float, away: float, rho: float = 0.0, tail: float = TAIL
) -> tuple[np.ndarray, float]:
    """Grow the grid until less than `tail` of the mass is left out."""
    size = 8
    while True:
        goals = np.arange(size)
        log_factorial = gammaln(goals + 1)
        p_home, p_away = (
            np.exp(goals * np.log(mean) - mean - log_factorial) for mean in (home, away)
        )
        left_home, left_away = pdtrc(size - 1, home), pdtrc(size - 1, away)
        omitted = float(left_home + left_away - left_home * left_away)
        if omitted < tail:
            break
        size += 4
    matrix = np.outer(p_home, p_away)
    matrix[0, 0] *= 1 - home * away * rho
    matrix[0, 1] *= 1 + home * rho
    matrix[1, 0] *= 1 + away * rho
    matrix[1, 1] *= 1 - rho
    return matrix, omitted


def outcome_probabilities(matrix: np.ndarray) -> tuple[float, ...]:
    """Home, draw and away, normalised over the scores kept."""
    shares = np.array(
        [np.tril(matrix, -1).sum(), np.trace(matrix), np.triu(matrix, 1).sum()]
    )
    return tuple(float(p) for p in shares / shares.sum())
