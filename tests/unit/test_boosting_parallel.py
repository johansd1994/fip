"""How the parallel fitter handles failures and starts its processes."""

import time

import pytest

from src.ml.baselines.contract import NotConverged
from src.ml.baselines.frequencies import Frequencies
from src.ml.boosting import parallel
from src.ml.boosting.models import XGBoost
from src.ml.boosting.parallel import fitter
from src.ml.evaluation.walk import build_blocks
from tests.synthetic_models import world

HYPER = {"trees": 5.0, "depth": 2.0, "min_leaf": 20.0, "strength": 10.0}


class Refused(XGBoost):
    def job(self, history, block, hyper):
        raise NotConverged("sin datos")


class Broken:
    def job(self, history, block, hyper):
        return int, ("not a number",)


class Slow:
    def job(self, history, block, hyper):
        return time.sleep, (0.5,)


@pytest.fixture(scope="module")
def data():
    return world(leagues=("39",))


@pytest.mark.parametrize("workers", [1, 2])
def test_a_refused_fit_becomes_a_fallback_and_the_order_is_kept(data, workers):
    models = {"m0": Frequencies(), "m5": XGBoost(data.features), "bad": Refused(())}
    block = build_blocks(data)[-1]
    with fitter(workers, {}) as fit:
        requests = [(name, block, HYPER) for name in ("bad", "m5", "m0", "bad")]
        found = fit(models, data, requests)
    assert found[0] == found[3] == {"fallback": "sin datos"}
    assert found[1] == models["m5"].fit(data.matches, block.targets, HYPER)
    assert found[2] == models["m0"].fit(data.matches, block.targets, HYPER)


def test_an_error_cancels_the_fits_still_waiting(data):
    block = build_blocks(data)[-1]
    requests = [(name, block, HYPER) for name in ("broken", *["slow"] * 60)]
    start = time.perf_counter()
    with pytest.raises(ValueError, match="not a number"), fitter(2, {}) as fit:
        fit({"broken": Broken(), "slow": Slow()}, data, requests)
    assert time.perf_counter() - start < 12  # all of them would take 15 s


def test_processes_start_the_same_way_on_every_platform(monkeypatch):
    seen = {}

    class Pool(parallel.ProcessPoolExecutor):
        def __init__(self, **options):
            seen.update(options)
            super().__init__(**options)

    monkeypatch.setattr(parallel, "ProcessPoolExecutor", Pool)
    with fitter(2, {}):
        pass
    assert seen["mp_context"].get_start_method() == "spawn"
