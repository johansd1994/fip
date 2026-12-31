"""Stored card forecasts of matches, and how they did afterwards.

Reads what `cards cli upcoming --write` stored: no request computes anything.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.application.queries.common import Clock, Freshness, Scope, freshness_of
from src.application.queries.fixtures import Ref
from src.domain.cards import FORECAST_VERSION, at_least, poisson
from src.domain.upcoming import ENOUGH_MATCHES
from src.ml.evaluation.metrics import log_loss

_SHOWN = 3


@dataclass(frozen=True)
class StoredCardSide:
    expected_yellows: float
    league_mean: float
    sheet_date: datetime | None
    starters: tuple[tuple[Ref, float], ...]  # most at risk first


@dataclass(frozen=True)
class StoredCards:
    """The last forecast published before the current kickoff."""

    version: str
    computed_at: datetime
    published_at: datetime
    home: StoredCardSide
    away: StoredCardSide
    league_red_rate: float
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class CardRisk:
    player: Ref
    probability: float


@dataclass(frozen=True)
class CardsTeam:
    expected_yellows: float
    league_mean: float
    sheet_date: datetime | None
    players_at_risk: tuple[CardRisk, ...]


@dataclass(frozen=True)
class Cards:
    model_version: str
    computed_at: datetime
    published_at: datetime
    home: CardsTeam
    away: CardsTeam
    expected_total: float
    five_or_more: float
    league_red_rate: float
    warnings: tuple[str, ...]


def _team(side: StoredCardSide) -> CardsTeam:
    return CardsTeam(
        side.expected_yellows,
        side.league_mean,
        side.sheet_date,
        tuple(CardRisk(player, p) for player, p in side.starters[:_SHOWN]),
    )


def describe_cards(found: StoredCards) -> Cards:
    """The match total is the sum of the two Poisson counts."""
    total = found.home.expected_yellows + found.away.expected_yellows
    return Cards(
        found.version,
        found.computed_at,
        found.published_at,
        _team(found.home),
        _team(found.away),
        total,
        at_least(5, total),
        found.league_red_rate,
        found.warnings,
    )


@dataclass(frozen=True)
class StarterOutcome:
    probability: float
    baseline: float
    booked: bool | None


@dataclass(frozen=True)
class CardTeamMatch:
    expected: float
    league_mean: float
    total: int | None  # booked players; None is unknown
    starters: tuple[StarterOutcome, ...]  # the forecast ones who did start


@dataclass(frozen=True)
class CardMeasured:
    teams: tuple[CardTeamMatch, ...]


@dataclass(frozen=True)
class CardPerformanceSource:
    matches: Sequence[CardMeasured]  # finished, with a stored forecast
    scope: Scope


class CardPerformanceQueries(Protocol):
    def card_performance(self) -> CardPerformanceSource: ...


@dataclass(frozen=True)
class TeamYellowScores:
    n: int
    excluded_unknown: int
    log_loss: float | None
    league_mean_log_loss: float | None


@dataclass(frozen=True)
class CardStarterScores:
    n: int
    excluded_unknown: int
    brier: float | None
    league_share_brier: float | None


@dataclass(frozen=True)
class CardPerformance:
    model_version: str
    matches: int
    enough_sample: bool
    team_yellows: TeamYellowScores
    starters: CardStarterScores
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


def _mean(values: Sequence[float]) -> float | None:
    """Without anything to measure, unknown rather than zero."""
    return sum(values) / len(values) if values else None


def _team_scores(teams: Sequence[CardTeamMatch]) -> TeamYellowScores:
    known = [(t, t.total) for t in teams if t.total is not None]
    return TeamYellowScores(
        len(known),
        len(teams) - len(known),
        _mean([log_loss((poisson(y, t.expected),), 0) for t, y in known]),
        _mean([log_loss((poisson(y, t.league_mean),), 0) for t, y in known]),
    )


def _starter_scores(teams: Sequence[CardTeamMatch]) -> CardStarterScores:
    """As in the evaluation, a team-match with unknown cards counts for nothing."""
    listed = [(s, t.total is not None) for t in teams for s in t.starters]
    known = [(s, s.booked) for s, whole in listed if whole and s.booked is not None]
    return CardStarterScores(
        len(known),
        len(listed) - len(known),
        _mean([(s.probability - y) ** 2 for s, y in known]),
        _mean([(s.baseline - y) ** 2 for s, y in known]),
    )


class GetCardPerformance:
    def __init__(self, queries: CardPerformanceQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self) -> CardPerformance:
        found = self._queries.card_performance()
        teams = [team for match in found.matches for team in match.teams]
        # A finished match without any known team total has not been measured.
        matches = sum(any(t.total is not None for t in m.teams) for m in found.matches)
        return CardPerformance(
            model_version=FORECAST_VERSION,
            matches=matches,
            enough_sample=matches >= ENOUGH_MATCHES,
            team_yellows=_team_scores(teams),
            starters=_starter_scores(teams),
            as_of=found.scope.observed_at,
            source=found.scope.sources,
            freshness=freshness_of(found.scope, self._clock()),
        )
