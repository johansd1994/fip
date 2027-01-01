"""In-play probabilities at 90 minutes (docs/ml/04-in-play.md).

final goals = goals now + Poisson(lambda x share of goals left x factor by sendings-off)

None means unknown and is never turned into zero.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import exp
from typing import NamedTuple

from src.domain.fixtures import Score

FULL_TIME = 90
_MAX_LEFT = 25  # goals one side can still score; the rest is renormalised away

Outcomes = tuple[float, float, float]  # home, draw, away
Pair = tuple[int, int]  # home, away


class Goals(NamedTuple):
    """A known score; `Score` may be unknown."""

    home: int
    away: int


@dataclass(frozen=True)
class InPlayParams:
    # Index t: share of a match's goals scored after minute t; 91 values.
    remaining: Sequence[float]
    # short1, long1, short2, long2: one or two-or-more fewer, and the rival.
    factors: Mapping[str, float]


@dataclass(frozen=True)
class InPlayForecast:
    probabilities: Outcomes | None
    reason: str | None = None  # why there are no probabilities


@dataclass(frozen=True)
class MatchTimeline:
    """Goals and sendings-off of a match as (minute, side): 0 home, 1 away."""

    match_id: int
    season: int
    league: str
    home: int
    away: int
    goals: tuple[tuple[int, int], ...]
    sendings_off: tuple[tuple[int, int], ...]  # only players who were on the pitch

    def state(self, minute: int) -> tuple[Goals, Pair]:
        """What is known at a cut: the events of that minute and before."""

        def count(events: tuple[tuple[int, int], ...]) -> Pair:
            sides = [side for at, side in events if at <= minute]
            return sides.count(0), sides.count(1)

        return Goals(*count(self.goals)), count(self.sendings_off)

    @property
    def final(self) -> Goals:
        return self.state(FULL_TIME)[0]


def man_factors(params: InPlayParams, sent_off: Pair) -> tuple[float, float]:
    """(home, away) multipliers of the goals left; 1 with equal numbers."""
    short = sent_off[0] - sent_off[1]
    if not short:
        return 1.0, 1.0
    size = min(abs(short), 2)
    fewer, more = params.factors[f"short{size}"], params.factors[f"long{size}"]
    return (fewer, more) if short > 0 else (more, fewer)


def _poisson(mean: float) -> list[float]:
    found = [exp(-mean)]
    for k in range(1, _MAX_LEFT + 1):
        found.append(found[-1] * mean / k)
    return found


def _outcomes(score: Pair, left: tuple[float, float]) -> Outcomes:
    totals = [0.0, 0.0, 0.0]
    for i, p in enumerate(_poisson(left[0])):
        for j, q in enumerate(_poisson(left[1])):
            lead = score[0] + i - score[1] - j
            totals[0 if lead > 0 else 1 if lead == 0 else 2] += p * q
    mass = sum(totals)
    return totals[0] / mass, totals[1] / mass, totals[2] / mass


def forecast(
    params: InPlayParams,
    expected: tuple[float, float] | None,  # pre-match goals, home and away
    minute: int | None,
    score: Score | Goals,
    sent_off: Pair | None,
) -> InPlayForecast:
    if expected is None:
        return InPlayForecast(None, "no_pre_match_forecast")
    if minute is None:
        return InPlayForecast(None, "unknown_minute")
    if minute >= FULL_TIME:
        return InPlayForecast(None, "minute_90_or_later")  # added time is unknown
    if score.home is None or score.away is None:
        return InPlayForecast(None, "unknown_score")
    if sent_off is None:
        return InPlayForecast(None, "unknown_cards")
    if min(minute, score.home, score.away, *sent_off, *expected) < 0:
        raise ValueError("negative match state")
    share = params.remaining[minute]
    factors = man_factors(params, sent_off)
    home, away = (g * share * f for g, f in zip(expected, factors, strict=True))
    return InPlayForecast(_outcomes((score.home, score.away), (home, away)))
