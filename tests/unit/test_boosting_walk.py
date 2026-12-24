"""The walk-forward evaluation of M5 and M6 on the synthetic world."""

import json

import pytest

from src.ml.baselines.contract import predict_match
from src.ml.boosting.evaluation import (
    ABLATION,
    PLAN,
    BoostingGrids,
    boosting_models,
    evaluate_boosting,
)
from src.ml.evaluation.walk import build_blocks, evaluate
from tests.synthetic_models import world
from tests.unit.test_walk import GRIDS as BASE

GRIDS = BoostingGrids(
    frequencies=BASE.frequencies,
    elo=BASE.elo,
    # The sizes differ enough for the fits to finish out of order.
    xgboost=(
        {"trees": 60.0, "depth": 3.0, "min_leaf": 20.0},
        {"trees": 5.0, "depth": 2.0, "min_leaf": 60.0},
    ),
    lightgbm=(
        {"trees": 60.0, "depth": 3.0, "min_leaf": 20.0},
        {"trees": 5.0, "depth": 2.0, "min_leaf": 60.0},
    ),
)


def run(workers=1, **options):
    data = world(**options)
    return data, evaluate_boosting(data, GRIDS, workers=workers)


@pytest.fixture(scope="module")
def base():
    return run()


def test_the_plan_compares_on_the_same_matches_and_blocks_as_s05(base):
    data, result = base
    expected = [m.fixture_id for b in build_blocks(data) for m in b.targets]
    assert PLAN == ("m1", "m5", "m6")
    assert list(result.predictions) == ["m0", "m1", "m5", "m6", *ABLATION]
    for found in result.predictions.values():
        assert list(found) == expected
    s05 = evaluate(data, BASE)
    for name in ("m0", "m1"):
        assert result.hyperparameters[name] == s05.hyperparameters[name]
        assert result.params[name] == s05.params[name]
        assert result.predictions[name] == s05.predictions[name]
        assert result.calibrated[name] == s05.calibrated[name]


def test_the_ablation_reuses_the_hyperparameters_with_other_features(base):
    data, result = base
    block = build_blocks(data)[-1].key
    for name in ("m5", "m6"):
        assert result.hyperparameters[f"{name}_elo"] == result.hyperparameters[name]
        assert result.hyperparameters[f"{name}_all"] == result.hyperparameters[name]
        assert result.params[f"{name}_elo"][block]["features"] == ["elo_diff"]
        assert result.params[name][block]["features"] == list(data.features)
        assert result.params[f"{name}_all"][block]["features"] == list(data.active)
    assert len(data.active) == 23 > len(data.features) > 1
    assert not result.fallbacks


def test_reloaded_parameters_predict_as_the_evaluation_did(base):
    data, result = base
    by_id = {m.fixture_id: m for m in data.matches}
    block = build_blocks(data)[-1]
    models = boosting_models(data)
    m0 = result.params["m0"][block.key]
    for name in ("m5", "m6"):
        params = json.loads(json.dumps(result.params[name][block.key]))
        for target in block.targets:
            again = predict_match(
                models[name], params, models["m0"], m0, by_id[target.fixture_id]
            )
            assert again == result.predictions[name][target.fixture_id]


@pytest.mark.parametrize("workers", [1, 3])
def test_workers_and_reruns_change_nothing(base, workers):
    _, result = base
    _, again = run(workers)
    assert again == result


def test_a_later_result_changes_no_earlier_prediction(base):
    data, result = base
    changed = next(m for m in data.matches if m.split == "validation" and m.month == 11)
    other_data, other = run(scores={changed.fixture_id: (9, 0)})
    before = [
        m.fixture_id
        for b in build_blocks(data)
        for m in b.targets
        if m.cutoff < changed.known_at
    ]
    assert before
    for name in result.predictions:
        for fixture in before:
            assert result.predictions[name][fixture] == (
                other.predictions[name][fixture]
            ), (name, fixture)
            assert result.calibrated[name].get(fixture) == (
                other.calibrated[name].get(fixture)
            ), (name, fixture)
        assert result.predictions[name] != other.predictions[name], name
    assert other.hyperparameters == result.hyperparameters


def test_validation_results_cannot_change_the_hyperparameters(base):
    data, result = base
    scores = {m.fixture_id: (0, 4) for m in data.matches if m.split == "validation"}
    _, other = run(scores=scores)
    assert other.hyperparameters == result.hyperparameters
    assert other.grid == result.grid
