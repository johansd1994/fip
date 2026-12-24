"""L2 multinomial logistic regression, stored as plain coefficients."""

import warnings
from collections.abc import Sequence

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression

from src.ml.baselines.contract import NotConverged

# scikit-learn 1.10 renamed C to alpha = 1/C.
_ALPHA = "alpha" in LogisticRegression().get_params()


def fit_multinomial(x: np.ndarray, y: Sequence[int], c: float) -> dict:
    """y holds 0, 1, 2 for home, draw, away; all three must appear."""
    if len(set(y)) != 3:
        raise NotConverged("faltan resultados de alguna clase")
    strength = {"alpha": 1 / c} if _ALPHA else {"C": c}
    model = LogisticRegression(tol=1e-8, max_iter=2000, **strength)
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        try:
            model.fit(x, y)
        except (ConvergenceWarning, ValueError, FloatingPointError) as error:
            raise NotConverged("la regresión logística no converge") from error
    coef, intercept = model.coef_, model.intercept_
    if not (np.isfinite(coef).all() and np.isfinite(intercept).all()):
        raise NotConverged("coeficientes no finitos")
    return {"coef": coef.tolist(), "intercept": intercept.tolist()}


def softmax(params: dict, row: Sequence[float]) -> tuple[float, ...]:
    scores = np.asarray(params["coef"]) @ np.asarray(row, dtype=float)
    scores = scores + np.asarray(params["intercept"])
    shares = np.exp(scores - scores.max())
    return tuple(float(p) for p in shares / shares.sum())
