"""Outcome aggregates over matches of unsealed seasons."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from src.analytics.cohort import COHORT, Group
from src.analytics.stats import Mean, Rate, block_mean, rate


@dataclass(frozen=True)
class MatchResult:
    """One 90-minute result. It cannot be built for a sealed season."""

    league: str  # provider id
    season: str
    group: Group
    day: date
    home_goals: int
    away_goals: int
    home_points: int
    away_points: int

    def __post_init__(self) -> None:
        COHORT.require_open(self.season)


@dataclass(frozen=True)
class Summary:
    matches: int
    goals: Mean  # per match, both teams
    home: Rate
    draw: Rate
    away: Rate
    goal_difference: Mean  # home minus away
    home_points: Mean
    away_points: Mean


def summarise(matches: Sequence[MatchResult]) -> Summary:
    def of(value) -> Mean:
        return block_mean((m.day, value(m)) for m in matches)

    return Summary(
        len(matches),
        of(lambda m: m.home_goals + m.away_goals),
        rate(m.home_goals > m.away_goals for m in matches),
        rate(m.home_goals == m.away_goals for m in matches),
        rate(m.home_goals < m.away_goals for m in matches),
        of(lambda m: m.home_goals - m.away_goals),
        of(lambda m: m.home_points),
        of(lambda m: m.away_points),
    )
