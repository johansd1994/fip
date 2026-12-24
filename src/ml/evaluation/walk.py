"""Walk-forward over monthly blocks: tune on the train season, then compare.

Tuning blocks are January to June 2023 and only choose hyperparameters.
Comparison blocks are the validation months, and test blocks the months of an
opened season, if the data has any. Each block is fitted on what was known at its
first cutoff, and every model predicts the same matches.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from src.ml.baselines.contract import (
    Data,
    Match,
    Model,
    NotConverged,
    Params,
    Prediction,
    first_cutoff,
    predict_match,
)
from src.ml.baselines.dixon_coles import DixonColes
from src.ml.baselines.elo import EloModel
from src.ml.baselines.frequencies import Frequencies
from src.ml.baselines.logistic import FeatureLogistic
from src.ml.baselines.poisson import PoissonModel
from src.ml.evaluation.calibration import apply_temperature, fit_temperature
from src.ml.evaluation.metrics import log_loss
from src.ml.splits import LabelledMatch, month_key, walk_forward_folds

TUNING_MONTHS = tuple(f"2023-{month:02d}" for month in range(1, 7))
ORDER = ("m0", "m1", "m2", "m3", "m4")  # simplest first
Hyper = Mapping[str, float]
# Models in evaluation order, M0 first, each with its grid; or the name of an
# earlier model whose chosen hyperparameters it takes.
Plan = Sequence[tuple[str, Sequence[Hyper] | str]]


class NotEnoughData(ValueError):
    """No month to tune on, or none to compare."""


@dataclass(frozen=True)
class Grids:
    """Declared before looking at results; strongest regularisation first."""

    frequencies: tuple[Hyper, ...] = tuple(
        {"strength": s} for s in (300.0, 100.0, 30.0, 10.0, 1.0)
    )
    elo: tuple[Hyper, ...] = tuple(
        {"k": k, "home_advantage": h}
        for k in (10.0, 20.0, 30.0, 40.0)
        for h in (0.0, 40.0, 60.0, 80.0, 100.0)
    )
    poisson: tuple[Hyper, ...] = tuple(
        {"ridge": r, "half_life": d}
        for r in (10.0, 3.0, 1.0)
        for d in (730.0, 365.0, 180.0, 90.0)
    )
    logistic: tuple[Hyper, ...] = tuple({"c": c} for c in (0.001, 0.01, 0.1, 1.0, 10.0))


DEFAULT_GRIDS = Grids()


@dataclass(frozen=True)
class Block:
    kind: str  # tuning, comparison or test
    month: str
    targets: tuple[Match, ...]  # every match of the month, with or without result

    @property
    def key(self) -> str:
        return f"{self.kind}-{self.month}"

    @property
    def first_cutoff(self) -> datetime:
        return first_cutoff(self.targets)


@dataclass
class Evaluation:
    hyperparameters: dict[str, Hyper] = field(default_factory=dict)
    grid: dict[str, list[dict]] = field(default_factory=dict)
    params: dict[str, dict[str, Params]] = field(default_factory=dict)
    predictions: dict[str, dict[int, Prediction]] = field(default_factory=dict)
    calibrated: dict[str, dict[int, tuple[float, ...]]] = field(default_factory=dict)
    temperatures: dict[str, dict[str, float]] = field(default_factory=dict)
    fallbacks: list[dict] = field(default_factory=list)


def default_models(data: Data) -> dict[str, Model]:
    found: tuple[Model, ...] = (
        Frequencies(),
        EloModel(data),
        PoissonModel(),
        DixonColes(),
        FeatureLogistic(data),
    )
    return {model.name: model for model in found}


def build_blocks(data: Data) -> list[Block]:
    labelled = [
        LabelledMatch(m.fixture_id, m.split, m.kickoff, m.cutoff, m.known_at)
        for m in data.matches
        if m.known_at is not None
    ]
    blocks = []
    for kind, split, months in (
        ("tuning", "train", TUNING_MONTHS),
        ("comparison", "validation", None),
        ("test", "test", None),  # only data of an opened season has any
    ):
        for fold in walk_forward_folds(labelled, split=split, months=months):
            targets = tuple(
                m
                for m in data.matches
                if m.split == split and month_key(m.kickoff) == fold.month
            )
            blocks.append(Block(kind, fold.month, targets))
    return blocks


def _fit(model: Model, data: Data, block: Block, hyper: Hyper) -> Params:
    try:
        return model.fit(data.matches, block.targets, hyper)
    except NotConverged as error:
        return {"fallback": str(error)}


def _predict(
    models: Mapping[str, Model],
    name: str,
    params: Params,
    m0: Params,
    block: Block,
) -> dict[int, Prediction]:
    return {
        match.fixture_id: predict_match(models[name], params, models["m0"], m0, match)
        for match in block.targets
    }


Request = tuple[str, Block, Hyper]  # model, block, hyperparameters
# Fits in the order requested, whatever order they finish in.
Fitter = Callable[[Mapping[str, Model], Data, Sequence[Request]], list[Params]]


def fit_serially(
    models: Mapping[str, Model], data: Data, requests: Sequence[Request]
) -> list[Params]:
    return [_fit(models[n], data, block, hyper) for n, block, hyper in requests]


def _select(
    models: Mapping[str, Model],
    name: str,
    grid: Sequence[Hyper],
    data: Data,
    tuning: Sequence[Block],
    m0: Mapping[str, Params],
    fitter: Fitter,
) -> tuple[Hyper, list[dict]]:
    """Lowest pooled LogLoss on the tuning blocks; the first one wins a tie."""
    rows: list[dict] = []
    scores: list[float] = []
    fitted = iter(
        fitter(models, data, [(name, block, h) for h in grid for block in tuning])
    )
    for hyper in grid:
        losses, fallbacks = [], 0
        for block in tuning:
            params = next(fitted)
            base = params if name == "m0" else m0[block.key]
            found = _predict(models, name, params, base, block)
            for match in block.targets:
                if match.outcome is None:
                    continue
                prediction = found[match.fixture_id]
                fallbacks += "fallback_m0" in prediction.flags
                losses.append(log_loss(prediction.probabilities, match.outcome))
        scores.append(float(np.mean(losses)))
        rows.append(
            {
                "hyperparameters": dict(hyper),
                "log_loss": scores[-1],
                "n": len(losses),
                "fallbacks": fallbacks,
            }
        )
    return rows[scores.index(min(scores))]["hyperparameters"], rows


def _record_fallbacks(
    name: str, block: Block, params: Params, found: Mapping[int, Prediction]
) -> list[dict]:
    scope = {"model": name, "block": block.key}
    if params.get("fallback"):
        return [{**scope, "reason": params["fallback"]}]
    records = [{**scope, **failure} for failure in params.get("failures", [])]
    # The total of the block: it includes the matches of the failures above.
    replaced = sum("fallback_m0" in p.flags for p in found.values())
    if replaced:
        reason = "total de partidos del bloque predichos con M0"
        records.append({**scope, "reason": reason, "n": replaced})
    return records


def _calibrate(result: Evaluation, name: str, blocks: Sequence[Block]) -> None:
    """Each block after tuning: fitted on earlier out-of-sample predictions only."""
    earlier: list[Match] = []
    predictions = result.predictions[name]
    for block in blocks:
        if block.kind != "tuning":
            seen = [m for m in earlier if m.known_by(block.first_cutoff)]
            temperature = fit_temperature(
                np.array(
                    [predictions[m.fixture_id].probabilities for m in seen]
                ).reshape(-1, 3),
                np.array([m.outcome for m in seen], dtype=int),
            )
            result.temperatures[name][block.key] = temperature
            scaled = apply_temperature(
                np.array(
                    [predictions[m.fixture_id].probabilities for m in block.targets]
                ),
                temperature,
            )
            for match, row in zip(block.targets, scaled, strict=True):
                result.calibrated[name][match.fixture_id] = tuple(map(float, row))
        earlier += [m for m in block.targets if m.outcome is not None]


def _fit_blocks(
    result: Evaluation,
    name: str,
    models: Mapping[str, Model],
    blocks: Sequence[Block],
    fitted: Sequence[Params],
    m0: Mapping[str, Params],
) -> None:
    """Keep the parameters of one model and what they predict, block by block."""
    for block, params in zip(blocks, fitted, strict=True):
        found = _predict(models, name, params, m0[block.key], block)
        result.params.setdefault(name, {})[block.key] = params
        result.predictions.setdefault(name, {}).update(found)
        result.fallbacks += _record_fallbacks(name, block, params, found)


def _start(result: Evaluation, name: str) -> None:
    result.params[name], result.predictions[name] = {}, {}
    result.calibrated[name], result.temperatures[name] = {}, {}


def walk_forward(
    data: Data,
    models: Mapping[str, Model],
    plan: Plan,
    fitter: Fitter = fit_serially,
) -> Evaluation:
    """Tune, fit every block and calibrate; the first model of the plan is M0."""
    blocks = build_blocks(data)
    tuning = [b for b in blocks if b.kind == "tuning"]
    if not tuning or len(tuning) == len(blocks):
        raise NotEnoughData(
            "faltan partidos para el ajuste (enero a junio de 2023) o la comparación"
        )
    result = Evaluation()
    m0: dict[str, Params] = {}
    for name, grid in plan:
        if isinstance(grid, str):
            grid = [result.hyperparameters[grid]]
        chosen, result.grid[name] = _select(
            models, name, grid, data, tuning, m0, fitter
        )
        result.hyperparameters[name] = chosen
        if not m0:  # M0 goes first: every other model falls back to it
            first = fitter(models, data, [(name, b, chosen) for b in blocks])
            m0 = {b.key: params for b, params in zip(blocks, first, strict=True)}
    for name, _ in plan:
        _start(result, name)
        fitted = (
            [m0[b.key] for b in blocks]
            if name == "m0"
            else fitter(
                models,
                data,
                [(name, b, result.hyperparameters[name]) for b in blocks],
            )
        )
        _fit_blocks(result, name, models, blocks, fitted, m0)
        _calibrate(result, name, blocks)
    return result


def walk_frozen(
    frozen: Data,
    opened: Data | None,
    models: Callable[[Data], Mapping[str, Model]],
    hyperparameters: Mapping[str, Hyper],
    fitter: Fitter = fit_serially,
) -> tuple[Evaluation, list[Block]]:
    """Nothing is tuned or chosen: M0 first, then every model as given.

    Tuning and comparison blocks only see the frozen data, so they are those of
    the original evaluation; `opened` adds its test blocks.
    """
    parts = [(frozen, build_blocks(frozen))]
    if opened is not None:
        parts.append((opened, [b for b in build_blocks(opened) if b.kind == "test"]))
    blocks = [block for _, found in parts for block in found]
    built = [(data, models(data), found) for data, found in parts]
    result = Evaluation(hyperparameters=dict(hyperparameters))
    m0: dict[str, Params] = {}
    for name in sorted(hyperparameters):  # m0 goes first
        _start(result, name)
        for data, known_models, found in built:
            fitted = fitter(
                known_models,
                data,
                [(name, block, hyperparameters[name]) for block in found],
            )
            if name == "m0":
                m0 |= {b.key: params for b, params in zip(found, fitted, strict=True)}
            _fit_blocks(result, name, known_models, found, fitted, m0)
        _calibrate(result, name, blocks)
    return result, blocks


def evaluate(data: Data, grids: Grids = DEFAULT_GRIDS) -> Evaluation:
    plan: Plan = (
        ("m0", grids.frequencies),
        ("m1", grids.elo),
        ("m2", grids.poisson),
        # M3 has no grid of its own: it takes the intensities chosen for M2.
        ("m3", "m2"),
        ("m4", grids.logistic),
    )
    return walk_forward(data, default_models(data), plan)
