"""Temperature scaling: one number that sharpens or softens probabilities."""

import numpy as np
from scipy.optimize import minimize_scalar

_FLOOR = 1e-15
_BOUNDS = (np.log(0.05), np.log(20.0))


def apply_temperature(probabilities: np.ndarray, temperature: float) -> np.ndarray:
    scores = np.log(np.clip(probabilities, _FLOOR, 1)) / temperature
    shares = np.exp(scores - scores.max(axis=1, keepdims=True))
    return shares / shares.sum(axis=1, keepdims=True)


def fit_temperature(probabilities: np.ndarray, outcomes: np.ndarray) -> float:
    """The temperature with the lowest LogLoss; 1 without data."""
    if not len(outcomes):
        return 1.0
    rows = np.arange(len(outcomes))

    def loss(log_temperature: float) -> float:
        found = apply_temperature(probabilities, float(np.exp(log_temperature)))
        return -float(np.log(np.clip(found[rows, outcomes], _FLOOR, 1)).mean())

    result = minimize_scalar(
        loss, bounds=_BOUNDS, method="bounded", options={"xatol": 1e-8}
    )
    return float(np.exp(result.x)) if result.success else 1.0
