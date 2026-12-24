"""M5 XGBoost and M6 LightGBM on the features before each match.

Missing values go in as NaN. Models are stored as the text formats of their
libraries, and every prediction, also the evaluation's, is read back from them.
Training is a module function of plain arrays, so it can run in another process.
"""

from collections.abc import Callable, Mapping, Sequence
from functools import lru_cache
from itertools import product
from typing import Any

import numpy as np

from src.ml.baselines.contract import (
    Match,
    NotConverged,
    Params,
    Prediction,
    first_cutoff,
    known,
)

SEED = 42
RATE = 0.03
# Strongest regularisation first, so a tie keeps the simpler model.
GRID: tuple[Mapping[str, float], ...] = tuple(
    {"trees": float(t), "depth": float(d), "min_leaf": float(leaf)}
    for t, d, leaf in product((100, 200, 400), (2, 3), (60, 20))
)

Job = tuple[Callable[..., Params], tuple[Any, ...]]


def min_hessian(rows: float, y: Sequence[int] | np.ndarray) -> float:
    """XGBoost bounds a leaf by its hessian sum, not by its rows.

    The multiclass hessian of a row is 2p(1-p). With the class shares of the
    training rows, averaged over the classes, this is what `rows` rows add up to
    at the start of boosting. It drifts as the trees sharpen the probabilities.
    """
    shares = np.bincount(np.asarray(y), minlength=3) / len(y)
    return float(rows * np.mean(2 * shares * (1 - shares)))


def _matrix(matches: Sequence[Match], names: Sequence[str]) -> np.ndarray:
    rows = [
        [np.nan if m.features[n] is None else m.features[n] for n in names]
        for m in matches
    ]
    return np.array(rows, dtype=float).reshape(len(matches), len(names))


def train_xgboost(
    x: np.ndarray, y: np.ndarray, hyper: Mapping[str, float], names: list[str]
) -> Params:
    import xgboost

    weight = min_hessian(hyper["min_leaf"], y)
    booster = xgboost.train(
        {
            "objective": "multi:softprob",
            "num_class": 3,
            "eta": RATE,
            "max_depth": int(hyper["depth"]),
            "min_child_weight": weight,
            "tree_method": "hist",
            "subsample": 1.0,
            "colsample_bytree": 1.0,
            "seed": SEED,
            "nthread": 1,
        },
        xgboost.DMatrix(x, label=y, missing=np.nan, nthread=1),
        num_boost_round=int(hyper["trees"]),
    )
    return {
        "features": names,
        "min_child_weight": weight,
        "model": booster.save_raw(raw_format="json").decode("utf-8"),
    }


def train_lightgbm(
    x: np.ndarray, y: np.ndarray, hyper: Mapping[str, float], names: list[str]
) -> Params:
    import lightgbm

    depth = int(hyper["depth"])
    booster = lightgbm.train(
        {
            "objective": "multiclass",
            "num_class": 3,
            "learning_rate": RATE,
            "max_depth": depth,
            "num_leaves": 2**depth - 1,
            "min_data_in_leaf": int(hyper["min_leaf"]),
            "bagging_fraction": 1.0,
            "feature_fraction": 1.0,
            "seed": SEED,
            "num_threads": 1,
            "deterministic": True,
            "force_row_wise": True,
            "verbosity": -1,
        },
        lightgbm.Dataset(x, label=y, feature_name=names),
        num_boost_round=int(hyper["trees"]),
    )
    # A feature never missing in training has no branch for a missing value:
    # LightGBM would read it as 0. Only features the trees use matter.
    used = booster.feature_importance("split")
    unseen = [
        name for i, name in enumerate(names) if used[i] and not np.isnan(x[:, i]).any()
    ]
    return {
        "features": names,
        "unseen_missing": unseen,
        "model": booster.model_to_string(),
    }


@lru_cache(maxsize=4)
def _xgboost(model: str) -> Any:
    import xgboost

    booster = xgboost.Booster()
    booster.load_model(bytearray(model, "utf-8"))
    booster.set_param({"nthread": 1})
    return booster


@lru_cache(maxsize=4)
def _lightgbm(model: str) -> Any:
    import lightgbm

    return lightgbm.Booster(model_str=model)


class _Boosting:
    name: str
    _train: Callable[..., Params]

    def __init__(self, features: Sequence[str]) -> None:
        self._features = list(features)

    def job(
        self,
        history: Sequence[Match],
        block: Sequence[Match],
        hyper: Mapping[str, float],
    ) -> Job:
        rows = known(history, first_cutoff(block))
        y = np.array([m.outcome for m in rows if m.outcome is not None], dtype=int)
        if len(set(y)) != 3:
            raise NotConverged("faltan resultados de alguna clase")
        x = _matrix(rows, self._features)
        return type(self)._train, (x, y, dict(hyper), list(self._features))

    def fit(
        self,
        history: Sequence[Match],
        block: Sequence[Match],
        hyper: Mapping[str, float],
    ) -> Params:
        train, arguments = self.job(history, block, hyper)
        return train(*arguments)

    def _shares(self, params: Params, row: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def predict(self, params: Params, match: Match) -> Prediction | None:
        names = params["features"]
        if any(match.features[n] is None for n in params.get("unseen_missing", ())):
            return None
        shares = self._shares(params, _matrix([match], names))
        missing = any(match.features[n] is None for n in names)
        return Prediction(
            tuple(map(float, shares)),
            flags=("missing_features",) if missing else (),
        )


class XGBoost(_Boosting):
    name = "m5"
    _train = staticmethod(train_xgboost)

    def _shares(self, params: Params, row: np.ndarray) -> np.ndarray:
        # The library's shares are float32 and miss a sum of 1 by about 1e-7.
        margins = _xgboost(params["model"]).inplace_predict(
            row, predict_type="margin", missing=np.nan
        )
        scores = np.asarray(margins, dtype=float)[0]
        shares = np.exp(scores - scores.max())
        return shares / shares.sum()


class LightGBM(_Boosting):
    name = "m6"
    _train = staticmethod(train_lightgbm)

    def _shares(self, params: Params, row: np.ndarray) -> np.ndarray:
        return _lightgbm(params["model"]).predict(row, num_threads=1)[0]


BOOSTING = {kind.name: kind for kind in (XGBoost, LightGBM)}
