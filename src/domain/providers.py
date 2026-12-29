"""Which source may write what, when several describe the same match."""

from dataclasses import dataclass
from datetime import datetime

from src.domain.fixtures import FINISHED_STATUSES, Score

API_FOOTBALL = "api_football"
ELEVEN_FOOTY = "eleven_footy"
OPEN_MATCHDAY = "open_matchday"
_PRIORITY = (API_FOOTBALL, ELEVEN_FOOTY, OPEN_MATCHDAY)  # highest first
# The offline replay of the live worker answers as API-Football, in test databases.
_STAND_INS = {"synthetic_replay": API_FOOTBALL}

# The models were evaluated on these: their results stay API-Football's.
_API_ONLY_SEASONS = frozenset({"2022", "2023", "2024"})


@dataclass(frozen=True)
class Observation:
    """What one source says about the parts of a match that must agree."""

    provider: str
    status: str
    kickoff_at: datetime
    regulation: Score


def priority_rank(provider: str) -> int:
    """0 is the highest. ValueError for a provider with no declared priority."""
    return _PRIORITY.index(_STAND_INS.get(provider, provider))


def is_primary(provider: str) -> bool:
    """The calendar provider: it may bring leagues and write any season."""
    return priority_rank(provider) == 0


def higher_than(provider: str) -> tuple[str, ...]:
    return _PRIORITY[: priority_rank(provider)]


def may_create(season: str, provider: str) -> bool:
    return is_primary(provider) or season not in _API_ONLY_SEASONS


def may_write(season: str, provider: str, status: str, stored: tuple[str, str]) -> bool:
    """Whether an observation may revise a match.

    stored: (highest priority provider that observed it, status).
    """
    if not may_create(season, provider):
        return False
    stored_provider, stored_status = stored
    if priority_rank(provider) == priority_rank(stored_provider):
        return True
    finished = status in FINISHED_STATUSES
    stored_finished = stored_status in FINISHED_STATUSES
    if priority_rank(provider) < priority_rank(stored_provider):
        return finished or not stored_finished
    return finished and not stored_finished


def _score(score: Score) -> str | None:
    return None if score.home is None else f"{score.home}-{score.away}"


def differences(
    stored: Observation, incoming: Observation
) -> list[tuple[str, str | None, str | None]]:
    """(field, stored, incoming) for each field that differs."""
    pairs = (
        ("status", stored.status, incoming.status),
        ("score_90", _score(stored.regulation), _score(incoming.regulation)),
        (
            "kickoff_at",
            stored.kickoff_at.isoformat(),
            incoming.kickoff_at.isoformat(),
        ),
    )
    return [(name, old, new) for name, old, new in pairs if old != new]
