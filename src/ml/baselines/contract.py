"""What every baseline shares: the matches it sees and fit/predict.

`fit` returns JSON-ready parameters for one monthly block; `predict` is a function
of those parameters and one match, so a stored model predicts exactly as the
evaluation did. State that moves within a block (Elo, form, team strengths) only
uses results known at the cutoff of the match it serves.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Protocol

from src.domain.features import EloParameters

OUTCOMES = ("H", "D", "A")

Params = dict[str, Any]


class NotConverged(Exception):
    """A fit has no usable solution: M0 takes its place, and it is recorded."""


@dataclass(frozen=True)
class Match:
    fixture_id: int
    league: str
    season: str
    split: str
    home: int
    away: int
    kickoff: datetime
    cutoff: datetime
    known_at: datetime | None  # when the result became known; None without one
    goals_home: int | None  # 90 minutes
    goals_away: int | None
    features: Mapping[str, float | int | None]
    new_team: bool = False  # a team that was not in this league the season before
    input_hash: str = ""  # of its stored feature row

    @property
    def outcome(self) -> int | None:
        if self.goals_home is None or self.goals_away is None:
            return None
        margin = self.goals_home - self.goals_away
        return 0 if margin > 0 else 1 if margin == 0 else 2

    @property
    def month(self) -> int:
        return self.kickoff.astimezone(UTC).month

    @property
    def day(self) -> str:
        return self.kickoff.astimezone(UTC).date().isoformat()

    def known_by(self, when: datetime) -> bool:
        return self.known_at is not None and self.known_at <= when


def known(history: Sequence[Match], cutoff: datetime) -> list[Match]:
    """The only way a fit reads results."""
    return [m for m in history if m.known_by(cutoff)]


def first_cutoff(block: Sequence[Match]) -> datetime:
    return min(m.cutoff for m in block)


@dataclass(frozen=True)
class Data:
    matches: tuple[Match, ...]  # open seasons, in (kickoff, fixture) order
    elo_differences: Callable[[EloParameters], Mapping[int, float]]
    features: tuple[str, ...]  # the ones M4, M5 and M6 may use
    active: tuple[str, ...] = ()  # every active one, for the ablation


@dataclass(frozen=True)
class Prediction:
    probabilities: tuple[float, ...]  # home, draw, away
    goals: tuple[float, float] | None = None  # expected home and away goals
    rho: float | None = None  # only the models with a score matrix set it
    omitted: float | None = None  # matrix mass beyond the last score
    flags: tuple[str, ...] = ()

    @property
    def valid(self) -> bool:
        numbers = (*self.probabilities, *(self.goals or ()))
        return (
            all(math.isfinite(n) and n >= 0 for n in numbers)
            and abs(sum(self.probabilities) - 1) < 1e-9
        )


class Model(Protocol):
    name: str

    def fit(
        self,
        history: Sequence[Match],
        block: Sequence[Match],
        hyper: Mapping[str, float],
    ) -> Params: ...

    def predict(self, params: Params, match: Match) -> Prediction | None:
        """None when these parameters cannot serve the match."""
        ...


def predict_match(
    model: Model, params: Params, m0: Model, m0_params: Params, match: Match
) -> Prediction:
    """The model's prediction, or M0's with a flag. Never silent."""
    found = None if params.get("fallback") else model.predict(params, match)
    if found is not None and found.valid:
        return found
    fallback = m0.predict(m0_params, match)
    assert fallback is not None
    return replace(fallback, flags=(*fallback.flags, "fallback_m0"))
