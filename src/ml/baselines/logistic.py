"""M4: multinomial logistic on the features with enough coverage."""

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from src.ml.baselines.contract import (
    Data,
    Match,
    NotConverged,
    Params,
    Prediction,
    first_cutoff,
    known,
)
from src.ml.baselines.multinomial import fit_multinomial, softmax
from src.ml.imputation import MedianImputer


def _rows(matches: Sequence[Match], names: Sequence[str]) -> list[dict[str, Any]]:
    return [
        {"split": m.split, **{name: m.features[name] for name in names}}
        for m in matches
    ]


def _matrix(rows: Sequence[Mapping[str, Any]], names: Sequence[str]) -> np.ndarray:
    """Values first, then one missing flag per feature."""
    columns = [*names, *(f"{name}_missing" for name in names)]
    return np.array([[row[c] for c in columns] for row in rows], dtype=float)


class FeatureLogistic:
    name = "m4"

    def __init__(self, data: Data) -> None:
        self._features = data.features

    def fit(
        self,
        history: Sequence[Match],
        block: Sequence[Match],
        hyper: Mapping[str, float],
    ) -> Params:
        names = list(self._features)
        matches = known(history, first_cutoff(block))
        rows = _rows(matches, names)
        try:
            imputer = MedianImputer.fit(
                [r for r in rows if r["split"] == "train"], names
            )
        except ValueError as error:
            raise NotConverged("sin valores de train para imputar") from error
        x = _matrix(imputer.transform(rows), names)
        mean, scale = x.mean(axis=0), x.std(axis=0)
        scale[scale == 0] = 1.0
        y = [m.outcome for m in matches if m.outcome is not None]
        return {
            "features": names,
            "medians": dict(imputer.medians),
            "mean": mean.tolist(),
            "scale": scale.tolist(),
            **fit_multinomial((x - mean) / scale, y, hyper["c"]),
        }

    def predict(self, params: Params, match: Match) -> Prediction:
        names = params["features"]
        imputer = MedianImputer(params["medians"])
        [row] = imputer.transform(_rows([match], names))
        x = (_matrix([row], names)[0] - params["mean"]) / params["scale"]
        missing = any(match.features[name] is None for name in names)
        return Prediction(
            softmax(params, x), flags=("imputed_features",) if missing else ()
        )
