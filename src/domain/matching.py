"""Recognising a match or a team that another source already created."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from src.domain.fixtures import InvalidFixture, Stage

# How far two sources may disagree on the date of one match.
_WINDOW = timedelta(days=3)


@dataclass(frozen=True)
class FixtureCandidate:
    """Same season, home and away, without an id of the incoming provider."""

    fixture_id: int
    kickoff_at: datetime
    stage: Stage


def _same_match(
    kickoff_at: datetime, stage: Stage, candidate: FixtureCandidate
) -> bool:
    # A league season crosses a home and away pair only once.
    if stage is candidate.stage is Stage.REGULAR_SEASON:
        return True
    return abs(candidate.kickoff_at - kickoff_at) <= _WINDOW


def match_opponent(
    kickoff_at: datetime, options: Sequence[tuple[int, FixtureCandidate]]
) -> int | None:
    """options: fixtures against the known opponent, each with the other team.

    Always within the window: a fixture of another week is another pair, and
    says nothing about who the unknown team is.
    """
    found = [t for t, c in options if abs(c.kickoff_at - kickoff_at) <= _WINDOW]
    return found[0] if len(found) == 1 else None


def match_fixture(
    kickoff_at: datetime, stage: Stage, candidates: Sequence[FixtureCandidate]
) -> int | None:
    """The candidate that is this match, or None for a new one."""
    matches = [c for c in candidates if _same_match(kickoff_at, stage, c)]
    if len(matches) > 1:
        raise InvalidFixture("DQ_FIXTURE_MATCH", "several fixtures could be this one")
    if matches:
        return matches[0].fixture_id
    if any(c.stage is stage for c in candidates):
        raise InvalidFixture("DQ_FIXTURE_MATCH", "kickoff_at is far from the fixture")
    return None


def match_team(
    names: Collection[str], candidates: Mapping[int, Collection[str]]
) -> int | None:
    """The candidate team with this normalised name; None when there is none."""
    if not candidates:
        return None
    found = [
        team_id
        for team_id, known in candidates.items()
        if not set(known).isdisjoint(names)
    ]
    if len(found) != 1:
        raise InvalidFixture("DQ_TEAM_MATCH", "team name matches no single known team")
    return found[0]
