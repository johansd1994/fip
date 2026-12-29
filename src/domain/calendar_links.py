"""Pairing the teams of two sources by when they played, and checking results."""

from collections import Counter, defaultdict
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from src.domain.fixtures import Score

_MINIMUM_MATCHES = 2
_DATE_TOLERANCE = timedelta(days=3)


@dataclass(frozen=True)
class Played:
    home: Hashable
    away: Hashable
    slot: Hashable  # competition, season, date and score


@dataclass(frozen=True)
class TeamMatch:
    team: Any
    confirmed: int  # matches that voted for it
    matches: int  # matches that found any candidate


def _best(votes: Mapping[Any, tuple[float, bool]]) -> Any:
    """The only key with the highest (weight, same name), else None."""
    top = max(votes.values())
    found = [key for key, value in votes.items() if value == top]
    return found[0] if len(found) == 1 else None


def link_teams(
    source: Sequence[Played],
    stored: Sequence[Played],
    source_names: Mapping[Any, str],
    stored_names: Mapping[Any, set[str]],
) -> dict[Any, TeamMatch]:
    """One to one. A match sharing its slot with n others splits its vote."""
    slots: dict[Hashable, list[Played]] = defaultdict(list)
    for match in stored:
        slots[match.slot].append(match)
    weight: dict[Any, dict[Any, float]] = defaultdict(lambda: defaultdict(float))
    confirmed: Counter = Counter()
    seen: Counter = Counter()
    for match in source:
        found = slots.get(match.slot, [])
        for side in ("home", "away"):
            team = getattr(match, side)
            others = {getattr(m, side) for m in found}
            seen[team] += bool(others)
            for other in others:
                weight[team][other] += 1 / len(found)
                confirmed[team, other] += 1
    votes: dict[Any, dict] = {}
    reverse: dict[Any, dict] = defaultdict(dict)
    for team, weights in weight.items():
        votes[team] = {}
        for other, total in weights.items():
            # The name only breaks ties of the calendar.
            same = source_names.get(team) in stored_names.get(other, set())
            value = (round(total, 6), same)
            votes[team][other] = reverse[other][team] = value
    links = {}
    for team, options in votes.items():
        other = _best(options)
        if (
            other is not None
            and _best(reverse[other]) == team
            and confirmed[team, other] >= _MINIMUM_MATCHES
            and confirmed[team, other] * 2 > seen[team]
        ):
            links[team] = TeamMatch(other, confirmed[team, other], seen[team])
    return links


# (key, home, away, day, 90-minute score, canceled)
Result = tuple[str, Any, Any, date, Score, bool]


def contradictions(ours: Sequence[Result], control: Sequence[Result]) -> set[str]:
    """Keys of ours that the control denies. Teams must share one id space.

    A league season crosses a home and away pair once, so the pair identifies
    the match.
    """
    theirs = {(c[1], c[2]): c for c in control}
    denied = set()
    for key, home, away, day, score, _ in ours:
        if score.home is None or (home, away) not in theirs:
            continue
        _, _, _, other_day, other_score, canceled = theirs[home, away]
        if canceled or (
            other_score.home is not None
            and (other_score != score or abs(other_day - day) > _DATE_TOLERANCE)
        ):
            denied.add(key)
    return denied
