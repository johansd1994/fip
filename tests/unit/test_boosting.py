"""M5 and M6 one by one. All data is synthetic."""

import json
import math
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest

from src.ml.baselines.contract import NotConverged, first_cutoff, known
from src.ml.boosting.models import GRID, SEED, LightGBM, XGBoost, min_hessian
from tests.synthetic_models import world

HYPER = {"trees": 20.0, "depth": 3.0, "min_leaf": 20.0}
KINDS = (XGBoost, LightGBM)


@pytest.fixture(scope="module")
def data():
    return world()


@pytest.fixture(scope="module")
def block(data):
    return [m for m in data.matches if m.split == "validation" and m.month == 11]


def test_the_grid_is_the_declared_one_with_the_strongest_first():
    found = [(h["trees"], h["depth"], h["min_leaf"]) for h in GRID]
    assert len(set(found)) == 12
    assert {t for t, _, _ in found} == {100.0, 200.0, 400.0}
    assert {(d, leaf) for _, d, leaf in found} == {(2, 20), (2, 60), (3, 20), (3, 60)}
    assert found == sorted(found, key=lambda h: (h[0], h[1], -h[2]))


@pytest.mark.parametrize("kind", KINDS)
def test_training_rows_are_the_known_ones_with_missing_values_as_nan(kind, data, block):
    _, (x, y, _, names) = kind(data.features).job(data.matches, block, HYPER)
    rows = known(data.matches, first_cutoff(block))
    assert names == list(data.features)
    assert x.shape == (len(rows), len(names)) and list(y) == [m.outcome for m in rows]
    missing = np.array([[m.features[n] is None for n in names] for m in rows])
    assert missing.any()
    assert (np.isnan(x) == missing).all()


@pytest.mark.parametrize("kind", KINDS)
def test_stored_parameters_are_plain_text_and_predict_bit_for_bit(kind, data, block):
    model = kind(data.features)
    params = model.fit(data.matches, block, HYPER)
    again = json.loads(json.dumps(params, allow_nan=False))
    assert isinstance(again["model"], str)
    for match in block:
        found = model.predict(params, match)
        assert kind(data.features).predict(again, match) == found
        assert found.valid and found.goals is None
    assert model.fit(data.matches, block, HYPER) == params


def test_the_fixed_settings_reach_the_libraries(data, block):
    xgb = XGBoost(data.features).fit(data.matches, block, HYPER)
    trees = json.loads(xgb["model"])["learner"]["gradient_booster"]["model"]
    assert len(trees["trees"]) == 3 * 20
    assert xgb["min_child_weight"] > 0
    lgbm = LightGBM(data.features).fit(data.matches, block, HYPER)["model"]
    for line in (
        f"[seed: {SEED}]",
        "[num_threads: 1]",
        "[deterministic: 1]",
        "[force_row_wise: 1]",
        "[learning_rate: 0.03]",
        "[max_depth: 3]",
        "[num_leaves: 7]",
        "[min_data_in_leaf: 20]",
        "[bagging_fraction: 1]",
        "[feature_fraction: 1]",
        "[early_stopping_round: 0]",
    ):
        assert line in lgbm


def test_the_minimum_leaf_becomes_the_hessian_of_that_many_rows():
    """XGBoost's multiclass hessian is 2p(1-p); here p is 1/2, 1/4, 1/4."""
    y = [0, 0, 1, 2]
    expected = 20 * (0.5 + 0.375 + 0.375) / 3
    assert math.isclose(min_hessian(20, y), expected)


@pytest.mark.parametrize("kind", KINDS)
def test_a_match_with_missing_features_is_flagged(kind, data, block):
    model = kind(data.features)
    params = model.fit(data.matches, block, HYPER)
    name = next(
        n for n in data.features if any(m.features[n] is None for m in data.matches)
    )
    empty = replace(block[0], features={**block[0].features, name: None})
    assert "missing_features" in model.predict(params, empty).flags


def test_lightgbm_refuses_a_missing_value_it_would_read_as_zero(data, block):
    """It has no missing branch for a feature that was never missing in training."""
    model = LightGBM(("elo_diff",))
    params = model.fit(data.matches, block, HYPER)
    assert params["unseen_missing"] == ["elo_diff"]
    empty = replace(block[0], features={**block[0].features, "elo_diff": None})
    assert model.predict(params, empty) is None
    assert model.predict(params, block[0]) is not None


@pytest.mark.parametrize("kind", KINDS)
def test_a_fit_without_the_three_outcomes_does_not_converge(kind, data, block):
    wins = [m for m in data.matches if m.outcome == 0]
    with pytest.raises(NotConverged):
        kind(data.features).fit(wins, block, HYPER)


def test_the_boosting_libraries_are_imported_only_when_needed():
    code = (
        "import sys, src.pipelines.models.cli, src.ml.boosting.models;"
        "print([m for m in ('xgboost', 'lightgbm') if m in sys.modules])"
    )
    found = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert found.stdout.strip() == "[]"
