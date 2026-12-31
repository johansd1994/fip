"""Walk-forward of the card forecast: choose in 2022/23, score 2023/24 once."""

import json
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date
from itertools import product
from math import sqrt
from typing import Any

from src.analytics.stats import REPLICATES, SEED
from src.domain.cards import (
    CardMatch,
    Context,
    History,
    Player,
    at_least,
    booked,
    booking_probability,
    expected_yellows,
    lineup_factor,
    poisson,
)
from src.ml.evaluation.bootstrap import date_mean
from src.ml.evaluation.decision import decide
from src.ml.evaluation.metrics import brier, log_loss
from src.pipelines.manifest import sha256

TUNING, EVALUATION = "2022", "2023"
WARM_UP = 100  # team-matches a league needs before a 2022/23 match is scored
PIECES = ("league", "team", "starters")  # simplest first
VARIANTS = ("actual", "probable")  # announced eleven, previous sheet's eleven
# Fixed before scoring. Ties keep the first: the stronger shrinkage.
HALF_LIVES = (None, 180.0)
TEAM_STRENGTHS = (80.0, 40.0, 20.0, 10.0, 5.0)  # matches
PLAYER_STRENGTHS = (7200.0, 3600.0, 1800.0, 900.0, 450.0)  # minutes
BY_POSITION = (False, True)
WEIGHTS = (0.0, 0.5, 1.0)


class NotEnoughData(Exception):
    """A season without anything to choose or score with; the argument is it."""


@dataclass(frozen=True)
class Starter:
    known: Player
    booked: bool | None  # None: did not start, or the data is unknown
    played_booked: bool  # booked in the match, starting or not


@dataclass(frozen=True)
class Row:
    """One team in one match, with what was known at the cutoff."""

    fixture_id: int
    day: date
    league: str
    season: str
    total: int
    red: bool
    warm: bool
    context: Context
    elevens: dict[str, tuple[Starter, ...]]  # by variant; mixed ids left out
    mixed: int  # starters of the actual eleven left out for their id


@dataclass(frozen=True)
class Team:
    strength: float
    half_life: float | None


@dataclass(frozen=True)
class Lineup:
    strength: float
    by_position: bool
    half_life: float | None
    weight: float  # of the eleven against the team's own tendency


def replay(
    matches: Sequence[CardMatch], half_life: float | None
) -> tuple[list[Row], dict[str, int]]:
    """A match is added only once its result was known at the target's cutoff."""
    history = History(half_life)
    arrivals = sorted(
        ((m.known_at, m.fixture_id, m) for m in matches if m.known_at is not None),
        key=lambda a: a[:2],
    )
    rows: list[Row] = []
    left = {"unknown_cards": 0, "no_league_history": 0}
    added = 0
    for match in sorted(matches, key=lambda m: (m.cutoff, m.fixture_id)):
        while added < len(arrivals) and arrivals[added][0] <= match.cutoff:
            history.add(arrivals[added][2])
            added += 1
        if not match.counts or match.known_at is None:
            continue
        for team in (match.home, match.away):
            total = booked(match.sheet(team))
            context = history.context(match, team)
            if total is None:
                left["unknown_cards"] += 1
            elif context is None:
                left["no_league_history"] += 1
            else:
                rows.append(_row(history, match, team, total, context))
    return rows, left


def _row(
    history: History, match: CardMatch, team: int, total: int, context: Context
) -> Row:
    sheet = {p.player: p for p in match.sheet(team)}
    actual = tuple(p.player for p in sheet.values() if p.starter)
    elevens = {}
    listed_by = (actual, history.previous_eleven(team) or ())
    for variant, listed in zip(VARIANTS, listed_by, strict=True):
        elevens[variant] = tuple(
            Starter(
                history.player(match, player),
                (
                    sheet[player].yellow
                    if player in sheet and sheet[player].starter
                    else None
                ),
                player in sheet and bool(sheet[player].yellow),
            )
            for player in listed
            if player not in history.mixed
        )
    return Row(
        fixture_id=match.fixture_id,
        day=match.kickoff.date(),
        league=match.league,
        season=match.season,
        total=total,
        red=any(p.red for p in sheet.values()),
        warm=history.known_rows(match.league) >= WARM_UP,
        context=context,
        elevens=elevens,
        mixed=sum(p in history.mixed for p in actual),
    )


def with_team_context(team: Sequence[Row], player: Sequence[Row]) -> list[Row]:
    """Player figures decay with their half-life, the team's with its own. Both
    replays hold the same rows in the same order."""
    return [replace(p, context=t.context) for t, p in zip(team, player, strict=True)]


def mean_yellows(row: Row, team: Team, lineup: Lineup, variant: str) -> dict:
    """Expected yellows of each piece."""
    eleven = [s.known for s in row.elevens[variant]]
    found = lineup_factor(eleven, lineup.strength, lineup.by_position)
    return {
        "league": row.context.mean,
        "team": expected_yellows(row.context, team.strength, None, 0.0),
        "starters": expected_yellows(row.context, team.strength, found, lineup.weight),
    }


def chances(starter: Starter, row: Row, team: Team, lineup: Lineup) -> dict:
    """Probability of a yellow of one starter, by piece."""
    own, rival = row.context.factors(team.strength)
    known = starter.known
    player = (
        rival
        * own ** (1 - lineup.weight)
        * known.rate_factor(lineup.strength, lineup.by_position)
        * known.expected_minutes
        / known.league_minutes
    )
    share = row.context.starter_share
    return {
        "league": share,
        "team": booking_probability(share, rival * own),
        "starters": booking_probability(share, player),
    }


def starters(
    rows: Sequence[Row], variant: str, everyone: bool = False
) -> Iterator[tuple[Row, Starter, bool]]:
    """Listed starters who started; with `everyone`, all listed ones."""
    for row in rows:
        for s in row.elevens[variant]:
            if everyone:
                yield row, s, s.played_booked
            elif s.booked is not None:
                yield row, s, s.booked


def count_loss(count: int, mean: float) -> float:
    return log_loss((poisson(count, mean),), 0)


def _mean(values: Iterable[float]) -> float:
    found = list(values)
    return sum(found) / len(found)


def _require(season: str, rows: Sequence[Row]) -> None:
    if not any(True for _ in starters(rows, "probable")):
        raise NotEnoughData(season)


def _best(candidates: Iterable[Any], loss: Callable[[Any], float]) -> tuple[Any, list]:
    scored = [(c, loss(c)) for c in candidates]
    grid = [{**asdict(c), "log_loss": value} for c, value in scored]
    return min(scored, key=lambda pair: pair[1])[0], grid


def choose(rows: dict[float | None, list[Row]]) -> tuple[Team, Lineup, Lineup, dict]:
    """Inside 2022/23, with the probable eleven: the team, then the player
    probability, then the weight of the eleven in the team total."""
    warm = {
        h: [r for r in found if r.season == TUNING and r.warm]
        for h, found in rows.items()
    }
    _require(TUNING, warm[None])
    team, team_grid = _best(
        (Team(s, h) for s, h in product(TEAM_STRENGTHS, HALF_LIVES)),
        lambda c: _mean(
            count_loss(r.total, expected_yellows(r.context, c.strength, None, 0.0))
            for r in warm[c.half_life]
        ),
    )
    joined = {
        h: with_team_context(warm[team.half_life], found) for h, found in warm.items()
    }

    def player_loss(c: Lineup) -> float:
        return _mean(
            log_loss((1 - p, p), int(hit))
            for row, s, hit in starters(joined[c.half_life], "probable")
            for p in [chances(s, row, team, c)["starters"]]
        )

    player, player_grid = _best(
        (
            Lineup(s, p, h, w)
            for s, p, h, w in product(
                PLAYER_STRENGTHS, BY_POSITION, HALF_LIVES, WEIGHTS
            )
        ),
        player_loss,
    )
    total, total_grid = _best(
        (replace(player, weight=w) for w in WEIGHTS),
        lambda c: _mean(
            count_loss(r.total, mean_yellows(r, team, c, "probable")["starters"])
            for r in joined[c.half_life]
        ),
    )
    grids = {
        "team": team_grid,
        "player": player_grid,
        "total": total_grid,
        "n": {
            "team_matches": len(warm[team.half_life]),
            "starters": sum(1 for _ in starters(joined[player.half_life], "probable")),
        },
    }
    return team, player, total, grids


def _interval(found: Iterable[tuple[date, float]]) -> dict:
    mean = date_mean(found)
    return {"n": mean.n, "value": mean.value, "low": mean.low, "high": mean.high}


def compare(days: Sequence[date], losses: dict[str, list[float]]) -> dict:
    """Mean loss of each piece, paired gains and which piece is accepted."""

    def paired(a: str, b: str) -> Iterator[tuple[date, float]]:
        for day, x, y in zip(days, losses[a], losses[b], strict=True):
            yield day, x - y

    means = {name: _mean(found) for name, found in losses.items()}
    decision = decide(PIECES, means, lambda a, b: date_mean(paired(a, b)))
    return {
        "loss": {k: _interval(zip(days, v, strict=True)) for k, v in losses.items()},
        # Positive: the first one is better than the second.
        "gain": {
            f"{a}_over_{b}": _interval(paired(b, a))
            for a, b in (
                ("team", "league"),
                ("starters", "league"),
                ("starters", "team"),
            )
        },
        "accepted": decision.choice,
        "steps": [
            {"candidate": s.candidate, "over": s.current, "reason": s.reason}
            for s in decision.steps
        ],
    }


def deciles(pairs: Sequence[tuple[float, float]]) -> list[dict]:
    """Ten groups of the same size, by forecast."""
    ordered = sorted(pairs)
    size = len(ordered)
    groups = (ordered[size * i // 10 : size * (i + 1) // 10] for i in range(10))
    return [
        {
            "n": len(g),
            "predicted": _mean(p for p, _ in g),
            "observed": _mean(y for _, y in g),
        }
        for g in groups
        if g
    ]


def _calibration(forecasts: dict, observed: Sequence[float]) -> dict:
    return {
        "predicted": {k: _mean(v) for k, v in forecasts.items()},
        "observed": _mean(observed),
        "calibration": {
            k: deciles(list(zip(v, observed, strict=True)))
            for k, v in forecasts.items()
        },
    }


def _binary(days: Sequence[date], p: dict, hit: Sequence[bool]) -> dict:
    """Log loss comparison, Brier score and calibration of yes or no forecasts."""
    found = compare(
        days,
        {
            k: [log_loss((1 - x, x), int(y)) for x, y in zip(v, hit, strict=True)]
            for k, v in p.items()
        },
    )
    found["brier"] = {
        # Of the event alone: half the two-class sum.
        k: _interval(
            (d, brier((1 - x, x), int(y)) / 2)
            for d, x, y in zip(days, v, hit, strict=True)
        )
        for k, v in p.items()
    }
    return found | _calibration(p, [float(y) for y in hit])


def _counts(days: Sequence[date], means: dict, observed: Sequence[int]) -> dict:
    """Log loss comparison, calibration and dispersion of count forecasts."""
    found = compare(
        days,
        {
            k: [count_loss(y, m) for y, m in zip(observed, v, strict=True)]
            for k, v in means.items()
        },
    )
    # Pearson: 1 under Poisson; above 1 the counts spread more than forecast.
    found["dispersion"] = {
        k: _mean((y - m) ** 2 / m for y, m in zip(observed, v, strict=True))
        for k, v in means.items()
    }
    return found | _calibration(means, observed)


def _columns(found: Sequence[dict]) -> dict[str, list[float]]:
    return {piece: [f[piece] for f in found] for piece in PIECES}


def score_team(rows: Sequence[Row], team: Team, total: Lineup, variant: str) -> dict:
    means = [mean_yellows(r, team, total, variant) for r in rows]
    return _counts([r.day for r in rows], _columns(means), [r.total for r in rows])


def score_match(rows: Sequence[Row], team: Team, total: Lineup, variant: str) -> dict:
    """The sum of both teams as one Poisson; matches with both teams known."""
    pairs: dict[int, list[Row]] = {}
    for row in rows:
        pairs.setdefault(row.fixture_id, []).append(row)
    both = [p for p in pairs.values() if len(p) == 2]
    days = [p[0].day for p in both]
    sides = [[mean_yellows(r, team, total, variant) for r in p] for p in both]
    means = {k: [a[k] + b[k] for a, b in sides] for k in PIECES}
    observed = [a.total + b.total for a, b in both]
    found = _counts(days, means, observed)
    found["five_or_more"] = _binary(
        days,
        {k: [at_least(5, m) for m in v] for k, v in means.items()},
        [y >= 5 for y in observed],
    )
    residuals = [
        [(r.total - s["team"]) / sqrt(s["team"]) for r, s in zip(p, f, strict=True)]
        for p, f in zip(both, sides, strict=True)
    ]
    # Between the two teams of a match; the Poisson sum assumes none.
    found["residual_correlation"] = _mean(a * b for a, b in residuals)
    return found


def score_starters(
    rows: Sequence[Row],
    team: Team,
    player: Lineup,
    variant: str,
    everyone: bool = False,
) -> dict:
    listed = list(starters(rows, variant, everyone))
    return _binary(
        [row.day for row, _, _ in listed],
        _columns([chances(s, row, team, player) for row, s, _ in listed]),
        [hit for _, _, hit in listed],
    )


def score_reds(rows: Sequence[Row]) -> dict:
    """The league share alone: there is no red card model."""
    return {
        "n": len(rows),
        "predicted": _mean(r.context.red_share for r in rows),
        "observed": _mean(float(r.red) for r in rows),
        "brier": _interval((r.day, (r.context.red_share - r.red) ** 2) for r in rows),
    }


def data_sha256(matches: Sequence[CardMatch]) -> str:
    ordered = sorted(matches, key=lambda m: m.fixture_id)
    return sha256(json.dumps([asdict(m) for m in ordered], default=str, sort_keys=True))


def evaluate(matches: Sequence[CardMatch]) -> dict:
    """The whole report; the same matches give the same content."""
    replays = {h: replay(matches, h) for h in HALF_LIVES}
    rows = {h: found for h, (found, _) in replays.items()}
    team, player, total, grids = choose(rows)
    # total differs from player only in its weight, so both read these rows.
    scored = [
        r
        for r in with_team_context(rows[team.half_life], rows[player.half_life])
        if r.season == EVALUATION
    ]
    _require(EVALUATION, scored)

    def block(found: Sequence[Row]) -> dict:
        return {
            variant: {
                "team": score_team(found, team, total, variant),
                "match": score_match(found, team, total, variant),
                "starters": score_starters(found, team, player, variant),
            }
            for variant in VARIANTS
        }

    results = block(scored)
    results["probable"]["all_listed"] = score_starters(
        scored, team, player, "probable", everyone=True
    )
    results["reds"] = score_reds(scored)
    results["by_league"] = {
        league: block([r for r in scored if r.league == league])
        for league in sorted({r.league for r in scored})
    }
    eleven = [s for r in scored for s in r.elevens["actual"]]
    previous = [s for r in scored for s in r.elevens["probable"]]
    return {
        "seed": SEED,
        "replicates": REPLICATES,
        "season_guard": sorted({m.season for m in matches}),
        "data_sha256": data_sha256(matches),
        "matches_read": len(matches),
        "candidates": {
            "half_life_days": HALF_LIVES,
            "team_strength_matches": TEAM_STRENGTHS,
            "player_strength_minutes": PLAYER_STRENGTHS,
            "prior_by_position": BY_POSITION,
            "lineup_weight": WEIGHTS,
            "warm_up_team_matches": WARM_UP,
        },
        "chosen": {
            "team": asdict(team),
            "player": asdict(player),
            "total": asdict(total),
        },
        "tuning": grids,
        "counts": {
            "excluded_both_seasons": replays[team.half_life][1],
            "evaluated_team_matches": len(scored),
            "starters_excluded_mixed_id": sum(r.mixed for r in scored),
            "starters_without_history": sum(not s.known.minutes for s in eleven),
            "team_matches_without_previous_sheet": sum(
                not r.elevens["probable"] for r in scored
            ),
            "probable_listed": len(previous),
            "probable_who_started": sum(s.booked is not None for s in previous),
        },
        "results": results,
    }
