"""M3: the M2 intensities plus the Dixon-Coles low-score dependence.

Two steps, not a joint likelihood: the intensities are the block-start M2 fit and
stay fixed while one rho per league is fitted on the matches known then.
"""

from collections.abc import Mapping, Sequence

import numpy as np
from scipy.optimize import minimize_scalar

from src.ml.baselines.contract import (
    Match,
    NotConverged,
    Params,
    first_cutoff,
    known,
)
from src.ml.baselines.poisson import LeagueSample, PoissonModel, fit_poisson
from src.ml.baselines.score_matrix import RHO_MARGIN, rho_bounds


def fit_rho(
    goals_home: np.ndarray,
    goals_away: np.ndarray,
    home: np.ndarray,
    away: np.ndarray,
    weights: np.ndarray,
) -> float:
    """Weighted likelihood of rho with every training cell kept positive."""
    bounds = [rho_bounds(h, a) for h, a in zip(home, away, strict=True)]
    low = max(b[0] for b in bounds) * RHO_MARGIN
    high = min(b[1] for b in bounds) * RHO_MARGIN
    # tau = 1 + slope * rho on the four low scores, 1 elsewhere.
    slope = np.select(
        [
            (goals_home == 0) & (goals_away == 0),
            (goals_home == 0) & (goals_away == 1),
            (goals_home == 1) & (goals_away == 0),
            (goals_home == 1) & (goals_away == 1),
        ],
        [-home * away, home, away, -1.0],
        0.0,
    )
    found = minimize_scalar(
        lambda rho: -float(weights @ np.log1p(slope * rho)),
        bounds=(low, high),
        method="bounded",
        options={"xatol": 1e-10},
    )
    if not found.success or not np.isfinite(found.x):
        raise NotConverged("rho no converge")
    return float(found.x)


class DixonColes(PoissonModel):
    name = "m3"

    def fit(
        self,
        history: Sequence[Match],
        block: Sequence[Match],
        hyper: Mapping[str, float],
    ) -> Params:
        params = super().fit(history, block, hyper)
        start = first_cutoff(block)
        for code, league in params["leagues"].items():
            if league is None:
                continue
            rows = [m for m in known(history, start) if m.league == code]
            sample = LeagueSample(rows, league["teams"])
            x, y, weights = sample.at(start, hyper["half_life"])
            try:
                # The same data and ridge as the block-start fit of M2.
                theta = fit_poisson(x, y, weights, hyper["ridge"])
                rates = np.exp(x @ theta)
                n = len(y) // 2  # home rows, then away rows
                league["rho"] = fit_rho(y[:n], y[n:], rates[:n], rates[n:], weights[:n])
            except NotConverged as error:
                params["failures"].append(
                    {"league": code, "day": None, "reason": str(error)}
                )
                params["leagues"][code] = None
        return params
