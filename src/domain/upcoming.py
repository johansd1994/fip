"""Rules of the predictions of matches that have not started (docs/ml/02)."""

from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from src.domain.fixtures import FINISHED_STATUSES, Stage

HORIZON = timedelta(days=7)
# Unplayed matches that should have started are still reported this long.
REPORTED_AFTER_KICKOFF = timedelta(hours=24)
RESULT_OVERDUE_AFTER = timedelta(days=1)
MIN_TEAM_MATCHES = 20
CLEAR_MARGIN = 0.10
FIRST_SEASON = 2022
ENOUGH_MATCHES = 100
SCHEDULED = "NS"
_COLOMBIA = timezone(timedelta(hours=-5))  # no daylight saving time


def season_of(instant: datetime) -> int:
    """Season Y runs from July 1 of Y to June 30 of Y+1, in Bogota."""
    local = instant.astimezone(_COLOMBIA)
    return local.year if local.month >= 7 else local.year - 1


def skip_reason(
    status: str, kickoff: datetime, stage: str, has_score: bool, instant: datetime
) -> str | None:
    """Why a match is not predicted, or None if it is."""
    if has_score or status in FINISHED_STATUSES:
        return "has_result"
    if status != SCHEDULED:
        return "not_scheduled"
    if kickoff <= instant:
        return "already_started"
    if stage != Stage.REGULAR_SEASON:
        return "not_regular_season"
    return None


def favourite(probabilities: Sequence[float]) -> int:
    """The likeliest of home, draw and away; the first one wins a tie."""
    return max(range(len(probabilities)), key=lambda i: probabilities[i])


def clear_favourite(probabilities: Sequence[float]) -> bool:
    first, second = sorted(probabilities, reverse=True)[:2]
    return first - second >= CLEAR_MARGIN - 1e-12


def _team(probabilities: Sequence[float]) -> int:
    home, _, away = probabilities
    return (home > away) - (home < away)


def models_agree(first: Sequence[float], second: Sequence[float]) -> bool:
    """False only when each rates a different team higher; the draw is no team."""
    return _team(first) * _team(second) >= 0


def likeliest_scores(
    matrix: Sequence[Sequence[float]], count: int = 3
) -> list[tuple[int, int, float]]:
    cells = [
        (home, away, value)
        for home, row in enumerate(matrix)
        for away, value in enumerate(row)
    ]
    return sorted(cells, key=lambda c: -c[2])[:count]


def over_goals(matrix: Sequence[Sequence[float]], line: float = 2.5) -> float:
    """Share of the scores kept with more goals than the line."""
    total = sum(map(sum, matrix))
    over = sum(
        value
        for home, row in enumerate(matrix)
        for away, value in enumerate(row)
        if home + away > line
    )
    return over / total


def match_warnings(stale: bool, team_matches: tuple[int, int]) -> tuple[str, ...]:
    found = []
    if stale:
        found.append("stale_results")
    if min(team_matches) < MIN_TEAM_MATCHES:
        found.append("low_history")
    return tuple(found)
