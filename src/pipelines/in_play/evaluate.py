"""The validation rule of docs/ml/04-in-play.md, applied to 2023/24.

Fixed before measuring: intervals resample matches, each match is the mean of its
own cuts, and a rule is accepted only if the lower end of its gain is above zero.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from src.adapters.providers.eleven_footy_events import SeasonNotAllowed
from src.domain.in_play import (
    FULL_TIME,
    InPlayParams,
    MatchTimeline,
    Outcomes,
    forecast,
)
from src.ml.evaluation.bootstrap import date_mean
from src.ml.evaluation.metrics import log_loss, reliability
from src.pipelines.in_play.fit import CUTS, HISTORY_DIFF, capped, params_of

EVALUATION_SEASON = 2023
_SIDES = ("home", "draw", "away")


@dataclass(frozen=True)
class Case:
    fixture_id: int
    league: str
    timeline: MatchTimeline
    expected: tuple[float, float]  # goals of the stored pre-match M3
    champion: Outcomes  # pre-match probabilities of the champion
    m3: Outcomes


def cuts_after(red: int) -> list[int]:
    """The minute after the sending-off, then the later standard cuts."""
    first = red + 1
    return [first, *(c for c in CUTS if c > first)] if first < FULL_TIME else []


def _outcome(case: Case) -> int:
    lead = case.timeline.final.home - case.timeline.final.away
    return 0 if lead > 0 else 1 if lead == 0 else 2


def _model(
    params: InPlayParams, case: Case, cut: int, with_factor: bool = True
) -> Outcomes:
    score, sent = case.timeline.state(cut)
    found = forecast(params, case.expected, cut, score, sent if with_factor else (0, 0))
    assert found.probabilities is not None  # every input is known here
    return found.probabilities


def _frequency(history: Mapping, case: Case, cut: int) -> Outcomes:
    """Past results of the same goal difference at that minute, plus one each."""
    score = case.timeline.state(cut)[0]
    seen = history[str(cut)][str(capped(score.home - score.away, HISTORY_DIFF))]
    total = sum(seen) + 3
    return (seen[0] + 1) / total, (seen[1] + 1) / total, (seen[2] + 1) / total


def _average(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _by_match(values: Iterable[float]) -> dict[str, Any]:
    """The paired bootstrap of dates, with each match as its own date."""
    found = date_mean(
        (date.fromordinal(index), value) for index, value in enumerate(values, 1)
    )
    return {"n": found.n, "value": found.value, "low": found.low, "high": found.high}


def _accepted(gain: Mapping[str, Any]) -> bool:
    return gain["low"] is not None and gain["low"] > 0


def _live(rows: Sequence[dict]) -> dict:
    """Rule 1 over these matches. Positive gain: the in-play model is better."""

    def gain(other: str) -> dict:
        return _by_match(
            _average(row[other]) - _average(row["in_play"]) for row in rows
        )

    found = {f"vs_{other}": gain(other) for other in ("champion", "m3", "history")}
    return {"matches": len(rows), "accepted": _accepted(found["vs_champion"])} | found


def _factor(rows: Sequence[tuple[list[float], list[float]]]) -> dict:
    """Rule 2: (loss with the factor, loss without it) by match."""
    gain = _by_match(_average(without) - _average(with_) for with_, without in rows)
    return {
        "matches": len(rows),
        "cuts": sum(len(with_) for with_, _ in rows),
        "accepted": _accepted(gain),
        "gain": gain,
        "loss_with": _by_match(_average(with_) for with_, _ in rows),
        "loss_without": _by_match(_average(without) for _, without in rows),
    }


def evaluate(model: Mapping[str, Any], cases: Sequence[Case]) -> dict[str, Any]:
    if unexpected := {c.timeline.season for c in cases} - {EVALUATION_SEASON}:
        raise SeasonNotAllowed(sorted(unexpected))
    params, history = params_of(model), model["history"]
    cases = sorted(cases, key=lambda c: c.fixture_id)
    sources = ("in_play", "champion", "m3", "history")
    rows: list[dict] = []
    red: list[tuple[str, list[float], list[float]]] = []
    no_cut = 0
    forecasts: dict[str, list[Outcomes]] = {s: [] for s in sources}
    outcomes: list[int] = []
    for case in cases:
        outcome = _outcome(case)
        losses: dict[str, list[float]] = {s: [] for s in sources}
        for cut in CUTS:
            found = (
                _model(params, case, cut),
                case.champion,
                case.m3,
                _frequency(history, case, cut),
            )
            for source, probabilities in zip(sources, found, strict=True):
                losses[source].append(log_loss(probabilities, outcome))
                forecasts[source].append(probabilities)
            outcomes.append(outcome)
        rows.append(losses | {"league": case.league})
        reds = case.timeline.sendings_off
        if not reds:
            continue
        cuts = cuts_after(reds[0][0])
        if not cuts:
            no_cut += 1
            continue
        with_, without = (
            [log_loss(_model(params, case, c, flag), outcome) for c in cuts]
            for flag in (True, False)
        )
        red.append((case.league, with_, without))
    leagues = sorted({c.league for c in cases})
    by_minute = {}
    for index, cut in enumerate(CUTS):
        by_minute[str(cut)] = {
            "loss": {s: _by_match(r[s][index] for r in rows) for s in sources},
            **{
                f"vs_{s}": _by_match(r[s][index] - r["in_play"][index] for r in rows)
                for s in sources[1:]
            },
        }
    return {
        "rule1": _live(rows)
        | {
            "loss": {s: _by_match(_average(r[s]) for r in rows) for s in sources},
            "by_minute": by_minute,
            "by_league": {
                name: _live([r for r in rows if r["league"] == name])
                for name in leagues
            },
        },
        "rule2": _factor([(w, wo) for _, w, wo in red])
        | {
            "matches_without_cut": no_cut,
            "by_league": {
                name: _factor([(w, wo) for league, w, wo in red if league == name])
                for name in leagues
                if any(league == name for league, _, _ in red)
            },
        },
        "rule3": {
            "vs_history": _live(rows)["vs_history"],
            "calibration": {
                source: {
                    side: [
                        asdict(b)
                        for b in reliability(
                            [p[i] for p in forecasts[source]],
                            [o == i for o in outcomes],
                        )
                    ]
                    for i, side in enumerate(_SIDES)
                }
                for source in ("in_play", "champion", "history")
            },
        },
    }
