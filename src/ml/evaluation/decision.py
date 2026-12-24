"""The decision rule: keep the simpler model unless a later one clearly wins."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from src.analytics.stats import Mean


@dataclass(frozen=True)
class Step:
    candidate: str
    current: str
    candidate_loss: float
    current_loss: float
    difference: Mean  # candidate minus current, paired by match
    replaced: bool
    reason: str


@dataclass(frozen=True)
class Decision:
    choice: str
    steps: tuple[Step, ...]


def decide(
    order: Sequence[str],
    losses: Mapping[str, float],
    difference: Callable[[str, str], Mean],
) -> Decision:
    """`order` goes from simplest to most complex; lower LogLoss is better."""
    current, steps = order[0], []
    for candidate in order[1:]:
        paired = difference(candidate, current)
        if losses[candidate] >= losses[current]:
            reason = "no mejora el LogLoss"
        elif paired.low is None or paired.high is None:
            reason = "mejora sin intervalo (muy pocas fechas)"
        elif paired.high >= 0:
            reason = "mejora no concluyente: el IC 95 % incluye el cero"
        else:
            reason = "mejora concluyente: el IC 95 % excluye el cero"
        replaced = reason.startswith("mejora concluyente")
        steps.append(
            Step(
                candidate,
                current,
                losses[candidate],
                losses[current],
                paired,
                replaced,
                reason,
            )
        )
        if replaced:
            current = candidate
    return Decision(current, tuple(steps))
