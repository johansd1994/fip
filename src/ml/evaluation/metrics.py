"""Per-match scores; averages and intervals live in src.analytics.stats."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import log

_FLOOR = 1e-15  # a zero probability is very wrong, not infinitely wrong


def log_loss(probabilities: Sequence[float], outcome: int) -> float:
    return -log(max(probabilities[outcome], _FLOOR))


def brier(probabilities: Sequence[float], outcome: int) -> float:
    """Multiclass: squared error summed over the three outcomes."""
    return sum((p - (i == outcome)) ** 2 for i, p in enumerate(probabilities))


def poisson_deviance(goals: int, expected: float) -> float:
    expected = max(expected, _FLOOR)
    term = goals * log(goals / expected) if goals else 0.0
    return 2 * (term - (goals - expected))


@dataclass(frozen=True)
class Bin:
    low: float
    high: float
    n: int
    predicted: float  # mean probability
    observed: float  # share of times it happened


def reliability(
    probabilities: Sequence[float], happened: Sequence[bool], bins: int = 10
) -> list[Bin]:
    """Equal-width bins; empty ones are left out."""
    found: dict[int, list[tuple[float, bool]]] = {}
    for p, hit in zip(probabilities, happened, strict=True):
        found.setdefault(min(int(p * bins), bins - 1), []).append((p, hit))
    return [
        Bin(
            index / bins,
            (index + 1) / bins,
            len(rows),
            sum(p for p, _ in rows) / len(rows),
            sum(hit for _, hit in rows) / len(rows),
        )
        for index, rows in sorted(found.items())
    ]
