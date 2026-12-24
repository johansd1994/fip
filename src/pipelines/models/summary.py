"""Metrics of the comparison blocks: every number carries its n."""

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date
from math import sqrt
from typing import Any

from src.analytics.stats import Mean
from src.ml.baselines.contract import OUTCOMES, Match
from src.ml.evaluation.bootstrap import date_mean
from src.ml.evaluation.decision import Decision, decide
from src.ml.evaluation.metrics import (
    Bin,
    brier,
    log_loss,
    poisson_deviance,
    reliability,
)
from src.ml.evaluation.walk import ORDER, Block, Evaluation

GOAL_MODELS = ("m0", "m2", "m3")
ALL = "all"
NEW_TEAMS = "new_teams"


@dataclass(frozen=True)
class Scores:
    log_loss: Mean
    brier: Mean


@dataclass(frozen=True)
class Goals:
    n: int  # team scores: two per match
    mae: Mean
    rmse: Mean
    deviance: Mean


@dataclass(frozen=True)
class Summary:
    matches: tuple[Match, ...]  # labelled comparison matches, the same for all
    official: dict[str, dict[str, Scores]]  # model, group: uncalibrated
    calibrated: dict[str, Scores]
    goals: dict[str, Goals]
    reliability: dict[str, dict[str, list[Bin]]]  # model, outcome
    decision: Decision
    flags: dict[str, dict[str, int]]


def _day(match: Match) -> date:
    return match.kickoff.astimezone(UTC).date()


def _mean(matches: Sequence[Match], value: Callable[[Match], float]) -> Mean:
    return date_mean((_day(m), value(m)) for m in matches)


def _scores(
    matches: Sequence[Match], probabilities: Callable[[Match], Sequence[float]]
) -> Scores:
    def outcome(match: Match) -> int:
        assert match.outcome is not None
        return match.outcome

    return Scores(
        _mean(matches, lambda m: log_loss(probabilities(m), outcome(m))),
        _mean(matches, lambda m: brier(probabilities(m), outcome(m))),
    )


def _root(found: Mean) -> Mean:
    """The square root is monotone, so it carries the interval over."""

    def root(value: float | None) -> float | None:
        return None if value is None else sqrt(value)

    return Mean(
        found.n,
        found.missing,
        root(found.value),
        root(found.low),
        root(found.high),
    )


def _goals(matches: Sequence[Match], result: Evaluation, name: str) -> Goals:
    observed = []  # (day, goals, expected)
    for match in matches:
        expected = result.predictions[name][match.fixture_id].goals
        if expected is None:
            continue
        for goals, mean in zip(
            (match.goals_home, match.goals_away), expected, strict=True
        ):
            assert goals is not None
            observed.append((_day(match), goals, mean))
    return Goals(
        len(observed),
        date_mean((d, abs(g - e)) for d, g, e in observed),
        _root(date_mean((d, (g - e) ** 2) for d, g, e in observed)),
        date_mean((d, poisson_deviance(g, e)) for d, g, e in observed),
    )


def paired_difference(
    matches: Sequence[Match], result: Evaluation, candidate: str, current: str
) -> Mean:
    """LogLoss of the candidate minus the current model, match by match."""

    def one(match: Match) -> float:
        assert match.outcome is not None
        found = [
            log_loss(
                result.predictions[name][match.fixture_id].probabilities, match.outcome
            )
            for name in (candidate, current)
        ]
        return found[0] - found[1]

    return _mean(matches, one)


def ablation(
    matches: Sequence[Match],
    result: Evaluation,
    variants: Sequence[tuple[str, str]],
) -> list[dict[str, Any]]:
    """`variants` are (model, base); the base has no difference to itself."""
    rows = []
    for name, base in variants:
        found = _scores(
            matches, lambda m: result.predictions[name][m.fixture_id].probabilities
        )
        difference = (
            None if name == base else paired_difference(matches, result, name, base)
        )
        rows.append(
            {
                "model": name,
                "log_loss": asdict(found.log_loss),
                "difference": None if difference is None else asdict(difference),
            }
        )
    return rows


def summarise(
    data_matches: Sequence[Match],
    result: Evaluation,
    order: Sequence[str] = ORDER,
    compared: Sequence[str] | None = None,
    *,
    split: str | None = None,
) -> Summary:
    """`order` is what gets reported; `compared`, what the decision rule reads.

    `split` narrows the matches when more than one has calibrated predictions.
    """
    compared = order if compared is None else compared
    matches = tuple(
        m
        for m in data_matches
        if m.fixture_id in result.calibrated["m0"]
        and m.outcome is not None
        and split in (None, m.split)
    )
    groups = {ALL: matches}
    for league in sorted({m.league for m in matches}):
        groups[league] = tuple(m for m in matches if m.league == league)
    groups[NEW_TEAMS] = tuple(m for m in matches if m.new_team)

    def official(name: str) -> Callable[[Match], Sequence[float]]:
        return lambda m: result.predictions[name][m.fixture_id].probabilities

    def calibrated(name: str) -> Callable[[Match], Sequence[float]]:
        return lambda m: result.calibrated[name][m.fixture_id]

    scores = {
        name: {key: _scores(found, official(name)) for key, found in groups.items()}
        for name in order
    }
    curves = {
        name: {
            outcome: reliability(
                [official(name)(m)[i] for m in matches],
                [m.outcome == i for m in matches],
            )
            for i, outcome in enumerate(OUTCOMES)
        }
        for name in order
    }
    losses = {name: scores[name][ALL].log_loss.value for name in compared}
    flags: dict[str, dict[str, int]] = {}
    for name in order:
        found: dict[str, int] = {}
        for match in matches:
            for flag in result.predictions[name][match.fixture_id].flags:
                found[flag] = found.get(flag, 0) + 1
        flags[name] = dict(sorted(found.items()))
    return Summary(
        matches,
        scores,
        {name: _scores(matches, calibrated(name)) for name in order},
        {name: _goals(matches, result, name) for name in GOAL_MODELS if name in order},
        curves,
        decide(
            compared,
            {name: value for name, value in losses.items() if value is not None},
            lambda a, b: paired_difference(matches, result, a, b),
        ),
        flags,
    )


def counts(
    data_matches: Sequence[Match], result: Evaluation, blocks: Sequence[Block]
) -> dict[str, Any]:
    labelled = {m.fixture_id for m in data_matches if m.outcome is not None}
    sizes = {
        block.key: sum(m.fixture_id in labelled for m in block.targets)
        for block in blocks
    }
    found = [
        {
            "block": block.key,
            "n": sizes[block.key],
            "temperature": {
                name: found.get(block.key)
                for name, found in result.temperatures.items()
            },
        }
        for block in blocks
    ]
    total = {
        kind: sum(sizes[b.key] for b in blocks if b.kind == kind)
        for kind in ("tuning", "comparison")
    }
    return {**total, "blocks": found}


def metric_rows(summary: Summary) -> list[dict[str, Any]]:
    """The reported numbers as data: one row per model, segment and metric."""
    rows = []

    def add(model: str, segment: str, metric: str, found: Mean, n: int) -> None:
        rows.append(
            {
                "model": model,
                "segment": segment,
                "metric": metric,
                "value": found.value,
                "n": n,
                "low": found.low,
                "high": found.high,
            }
        )

    for model, groups in summary.official.items():
        for segment, scores in groups.items():
            add(model, segment, "log_loss", scores.log_loss, scores.log_loss.n)
            add(model, segment, "brier", scores.brier, scores.brier.n)
        calibrated = summary.calibrated[model]
        for metric, found in (
            ("log_loss_calibrated", calibrated.log_loss),
            ("brier_calibrated", calibrated.brier),
        ):
            add(model, ALL, metric, found, found.n)
    for model, goals in summary.goals.items():
        for metric, found in (
            ("goals_mae", goals.mae),
            ("goals_rmse", goals.rmse),
            ("goals_deviance", goals.deviance),
        ):
            add(model, ALL, metric, found, goals.n)
    return rows


def decision_record(decision: Decision) -> dict[str, Any]:
    return asdict(decision)
