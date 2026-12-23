"""Deterministic statistics. A missing value is never zero: it is left out of the
denominator and counted as missing, and nothing over nothing is None."""

import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from math import exp, factorial, sqrt
from statistics import NormalDist, mean, variance

SEED = 42
REPLICATES = 1000
MIN_DATES = 10  # resampling fewer dates gives an interval that is far too narrow
_Z = NormalDist().inv_cdf(0.975)


@dataclass(frozen=True)
class Rate:
    numerator: int
    denominator: int
    missing: int
    value: float | None
    low: float | None  # Wilson 95%
    high: float | None


@dataclass(frozen=True)
class Mean:
    n: int
    missing: int
    value: float | None
    low: float | None  # 95%, bootstrap over match dates
    high: float | None


@dataclass(frozen=True)
class Frequency:
    goals: str
    observed: int
    observed_share: float
    poisson_share: float


def rate(outcomes: Iterable[bool | None]) -> Rate:
    seen = list(outcomes)
    known = [outcome for outcome in seen if outcome is not None]
    n, hits, missing = len(known), sum(known), len(seen) - len(known)
    if not n:
        return Rate(0, 0, missing, None, None, None)
    p = hits / n
    scale = 1 + _Z**2 / n
    centre = (p + _Z**2 / (2 * n)) / scale
    half = _Z * sqrt(p * (1 - p) / n + _Z**2 / (4 * n**2)) / scale
    low, high = max(0.0, centre - half), min(1.0, centre + half)
    return Rate(hits, n, missing, p, low, high)


def block_mean(
    observations: Iterable[tuple[date, float | None]],
    *,
    seed: int = SEED,
    replicates: int = REPLICATES,
    min_dates: int = MIN_DATES,
) -> Mean:
    """Matches of one date are resampled together. Few dates give no interval."""
    blocks: dict[date, list[float]] = {}
    missing = 0
    for day, value in observations:
        if value is None:
            missing += 1
        else:
            blocks.setdefault(day, []).append(value)
    sizes = [(sum(blocks[day]), len(blocks[day])) for day in sorted(blocks)]
    n = sum(size for _, size in sizes)
    if not n:
        return Mean(0, missing, None, None, None)
    value = sum(total for total, _ in sizes) / n
    if len(sizes) < min_dates:
        return Mean(n, missing, value, None, None)
    generator = random.Random(seed)
    means = []
    for _ in range(replicates):
        totals, counts = zip(*generator.choices(sizes, k=len(sizes)), strict=True)
        means.append(sum(totals) / sum(counts))
    means.sort()
    cut = int(0.025 * replicates)
    return Mean(n, missing, value, means[cut], means[replicates - 1 - cut])


def per90(total: float | None, minutes: float | None) -> float | None:
    if total is None or minutes is None or minutes <= 0:
        return None
    return total * 90 / minutes


def dispersion(values: Iterable[int | None]) -> float | None:
    """Sample variance over mean; 1 is what a Poisson count would give."""
    known = [value for value in values if value is not None]
    if len(known) < 2 or not mean(known):
        return None
    return variance(known) / mean(known)


def goal_frequencies(goals: Sequence[int | None], cap: int = 6) -> list[Frequency]:
    """Observed shares next to a Poisson with the same mean. Description only."""
    known = [value for value in goals if value is not None]
    if not known:
        return []
    n, average = len(known), sum(known) / len(known)
    expected = [exp(-average) * average**k / factorial(k) for k in range(cap)]
    observed = [known.count(k) for k in range(cap)]
    observed.append(n - sum(observed))
    expected.append(1 - sum(expected))
    labels = [*map(str, range(cap)), f"{cap}+"]
    return [
        Frequency(label, count, count / n, share)
        for label, count, share in zip(labels, observed, expected, strict=True)
    ]
