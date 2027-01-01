"""Goal profile by minute and man-advantage factors, fitted on 2010/11 to 2021/22.

A factor is goals scored over goals expected at eleven against eleven in the same
venue, phase of the match and goal difference, for the same team strengths.
"""

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

import numpy as np

from src.adapters.providers.eleven_footy_events import SeasonNotAllowed
from src.analytics.stats import REPLICATES, SEED
from src.domain.in_play import FULL_TIME, InPlayParams, MatchTimeline

FIT_SEASONS = tuple(range(2010, 2022))
CONTRAST_SEASON = 2022  # only shows the factors out of the fit
CUTS = (15, 30, 45, 60, 75)
STATES = ("short1", "long1", "short2", "long2")
_SHRINK = 6  # matches of league average added to each team's season
_DIFF = 2  # goal differences beyond this count as this one
HISTORY_DIFF = 3


def capped(value: int, limit: int) -> int:
    return max(-limit, min(limit, value))


def _strengths(
    matches: Sequence[MatchTimeline],
) -> Iterator[tuple[MatchTimeline, tuple[float, float]]]:
    """Expected goals of each side from its whole season, without this match.

    It describes the effect in matches already played; it never predicts.
    """
    teams: defaultdict = defaultdict(lambda: [0, 0, 0])  # played, for, against
    leagues: defaultdict = defaultdict(lambda: [0, 0])  # team-matches, goals
    for m in matches:
        goals = (m.final.home, m.final.away)
        for side, team in enumerate((m.home, m.away)):
            found = teams[m.season, m.league, team]
            found[0] += 1
            found[1] += goals[side]
            found[2] += goals[1 - side]
        leagues[m.season, m.league][0] += 2
        leagues[m.season, m.league][1] += sum(goals)
    for m in matches:
        count, total = leagues[m.season, m.league]
        mean = total / count
        goals = (m.final.home, m.final.away)
        attack, defence = [], []
        for side, team in enumerate((m.home, m.away)):
            played, scored, conceded = teams[m.season, m.league, team]
            prior, others = _SHRINK * mean, played - 1 + _SHRINK
            attack.append((scored - goals[side] + prior) / others / mean)
            defence.append((conceded - goals[1 - side] + prior) / others / mean)
        yield m, (mean * attack[0] * defence[1], mean * attack[1] * defence[0])


def _minutes(match: MatchTimeline) -> Iterator[tuple[int, tuple, str, int]]:
    """(side, cell, state, goals) for each side and minute, by what was known
    before that minute. Minutes 45 and 90 hold added time: their own phase."""
    score, sent = [0, 0], [0, 0]
    goals: defaultdict = defaultdict(list)
    reds: defaultdict = defaultdict(list)
    for minute, side in match.goals:
        goals[minute].append(side)
    for minute, side in match.sendings_off:
        reds[minute].append(side)
    for minute in range(1, FULL_TIME + 1):
        phase = minute if minute in (45, 90) else (minute - 1) // 15
        for side in (0, 1):
            cell = (side, phase, capped(score[side] - score[1 - side], _DIFF))
            short = sent[side] - sent[1 - side]
            if short:
                state = f"{'short' if short > 0 else 'long'}{min(abs(short), 2)}"
            else:
                state = "equal" if any(sent) else "full"
            yield side, cell, state, goals[minute].count(side)
        for side in goals[minute]:
            score[side] += 1
        for side in reds[minute]:
            sent[side] += 1


def _rates(matches: Sequence[MatchTimeline]) -> dict:
    """Goals per expected goal by cell, eleven against eleven; a second key
    without the goal difference serves a cell never seen."""
    found: defaultdict = defaultdict(lambda: [0, 0.0])
    for match, expected in _strengths(matches):
        for side, cell, state, scored in _minutes(match):
            if state == "full":
                for key in (cell, cell[:2]):
                    found[key][0] += scored
                    found[key][1] += expected[side]
    return {key: goals / exposure for key, (goals, exposure) in found.items()}


def _factors(matches: Sequence[MatchTimeline], rates: Mapping) -> dict:
    """Each factor with a 95% interval; whole matches are resampled."""
    observed = np.zeros((len(matches), len(STATES)))
    expected = np.zeros_like(observed)
    for index, (match, strength) in enumerate(_strengths(matches)):
        for side, cell, state, scored in _minutes(match):
            if state not in STATES:
                continue
            rate = rates.get(cell, rates.get(cell[:2]))
            if rate is None:
                continue
            column = STATES.index(state)
            observed[index, column] += scored
            expected[index, column] += rate * strength[side]
    result = {}
    for column, state in enumerate(STATES):
        seen = expected[:, column] > 0
        o, e = observed[seen, column], expected[seen, column]
        found = {"matches": int(seen.sum()), "goals": int(o.sum())}
        value = low = high = None
        if found["matches"]:
            rng = np.random.default_rng(SEED)
            draws = []
            for _ in range(REPLICATES):
                picked = rng.integers(0, len(o), len(o))
                weight = np.bincount(picked, minlength=len(o))
                draws.append(float(weight @ o / (weight @ e)))
            draws.sort()
            cut = int(0.025 * REPLICATES)
            value = float(o.sum() / e.sum())
            low, high = draws[cut], draws[REPLICATES - 1 - cut]
        result[state] = found | {"value": value, "low": low, "high": high}
    return result


def _remaining(goals: Sequence[int]) -> list[float]:
    """Index t: share of the goals scored after minute t."""
    return [sum(m > t for m in goals) / len(goals) for t in range(FULL_TIME + 1)]


def _history(matches: Sequence[MatchTimeline]) -> dict:
    """Final results (home, draw, away) by cut and goal difference."""
    found = {
        str(cut): {str(d): [0, 0, 0] for d in range(-HISTORY_DIFF, HISTORY_DIFF + 1)}
        for cut in CUTS
    }
    for m in matches:
        lead = m.final.home - m.final.away
        outcome = 0 if lead > 0 else 1 if lead == 0 else 2
        for cut in CUTS:
            score = m.state(cut)[0]
            diff = capped(score.home - score.away, HISTORY_DIFF)
            found[str(cut)][str(diff)][outcome] += 1
    return found


def fit(
    matches: Sequence[MatchTimeline], contrast: Sequence[MatchTimeline]
) -> dict[str, Any]:
    if unexpected := {m.season for m in matches} - set(FIT_SEASONS):
        raise SeasonNotAllowed(sorted(unexpected))
    if unexpected := {m.season for m in contrast} - {CONTRAST_SEASON}:
        raise SeasonNotAllowed(sorted(unexpected))
    matches = sorted(matches, key=lambda m: m.match_id)
    contrast = sorted(contrast, key=lambda m: m.match_id)
    rates = _rates(matches)
    minutes = [minute for m in matches for minute, _ in m.goals]
    home, away = (
        _remaining([minute for m in matches for minute, s in m.goals if s == side])
        for side in (0, 1)
    )
    return {
        "seasons": sorted({m.season for m in matches}),
        "contrast_season": CONTRAST_SEASON,
        "matches": len(matches),
        "matches_with_sending_off": sum(bool(m.sendings_off) for m in matches),
        "contrast_matches": len(contrast),
        "factors": _factors(matches, rates),
        "contrast_factors": _factors(contrast, rates),
        "remaining": _remaining(minutes),
        # One profile for both venues; this is how far apart theirs are.
        "venue_profile_gap": max(abs(a - b) for a, b in zip(home, away, strict=True)),
        "history": _history(matches),
    }


def params_of(artifact: Mapping[str, Any]) -> InPlayParams:
    factors = artifact["factors"]
    return InPlayParams(
        remaining=tuple(artifact["remaining"]),
        # A state never observed has no effect to apply.
        factors={
            s: 1.0 if factors[s]["value"] is None else factors[s]["value"]
            for s in STATES
        },
    )
