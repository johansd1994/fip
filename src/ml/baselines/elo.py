"""M1: multinomial logistic on the Elo difference before each match."""

from collections.abc import Mapping, Sequence

import numpy as np

from src.domain.features import EloParameters
from src.ml.baselines.contract import (
    Data,
    Match,
    Params,
    Prediction,
    first_cutoff,
    known,
)
from src.ml.baselines.multinomial import fit_multinomial, softmax

_SCALE = 400.0
_PENALTY_C = 1e4  # one feature: the penalty is negligible on purpose


class EloModel:
    name = "m1"

    def __init__(self, data: Data) -> None:
        self._data = data

    def _differences(self, hyper: Mapping[str, float]) -> Mapping[int, float]:
        return self._data.elo_differences(
            EloParameters(hyper["k"], hyper["home_advantage"])
        )

    def fit(
        self,
        history: Sequence[Match],
        block: Sequence[Match],
        hyper: Mapping[str, float],
    ) -> Params:
        rows = known(history, first_cutoff(block))
        differences = self._differences(hyper)
        x = np.array([[differences[m.fixture_id] / _SCALE] for m in rows])
        y = [m.outcome for m in rows if m.outcome is not None]
        return {"elo": dict(hyper), **fit_multinomial(x, y, _PENALTY_C)}

    def predict(self, params: Params, match: Match) -> Prediction:
        difference = self._differences(params["elo"])[match.fixture_id]
        return Prediction(softmax(params, [difference / _SCALE]))
