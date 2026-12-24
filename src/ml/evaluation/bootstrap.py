"""The bootstrap over match dates of src.analytics.stats, vectorised.

The same date sets always get the same resamples, so two models, or a difference
between them, are compared on the same resampled dates.
"""

from collections.abc import Iterable
from datetime import date
from functools import lru_cache

import numpy as np

from src.analytics.stats import MIN_DATES, REPLICATES, SEED, Mean


@lru_cache(maxsize=64)
def _draws(dates: int) -> np.ndarray:
    return np.random.default_rng(SEED).integers(0, dates, (REPLICATES, dates))


def date_mean(observations: Iterable[tuple[date, float]]) -> Mean:
    """Mean with a 95% interval; matches of one date are resampled together."""
    rows = list(observations)
    if not rows:
        return Mean(0, 0, None, None, None)
    days, index = np.unique([day.toordinal() for day, _ in rows], return_inverse=True)
    totals = np.bincount(index, weights=[value for _, value in rows])
    counts = np.bincount(index)
    value = float(totals.sum() / counts.sum())
    if len(days) < MIN_DATES:
        return Mean(len(rows), 0, value, None, None)
    draws = _draws(len(days))
    means = np.sort(totals[draws].sum(axis=1) / counts[draws].sum(axis=1))
    cut = int(0.025 * REPLICATES)
    return Mean(
        len(rows), 0, value, float(means[cut]), float(means[REPLICATES - 1 - cut])
    )
