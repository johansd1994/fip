"""How the parallel fitter handles failures and starts its processes."""

from concurrent.futures import Future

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


def refuse():
    raise NotConverged("no converge")


class RefusedInTraining:
    def job(self, history, block, hyper):
        return refuse, ()


class Recorded:
    def job(self, history, block, hyper):
        return int, ("1",)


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


@pytest.mark.parametrize("workers", [1, 2])
def test_a_fit_refused_while_training_becomes_the_same_fallback(data, workers):
    block = build_blocks(data)[-1]
    models = {"m0": Frequencies(), "bad": RefusedInTraining()}
    with fitter(workers, {}) as fit:
        found = fit(models, data, [("bad", block, HYPER), ("m0", block, HYPER)])
    assert found[0] == {"fallback": "no converge"}
    assert found[1] == models["m0"].fit(data.matches, block.targets, HYPER)


class Stalled:
    """A pool whose first job fails and whose other jobs never start."""

    def __init__(self, **options):
        self.futures = []

    def __enter__(self):
        return self

    def __exit__(self, *error):
        return None

    def submit(self, run, job):
        future = Future()
        if not self.futures:
            future.set_exception(ValueError("broken job"))
        self.futures.append(future)
        return future

    def shutdown(self, wait=True, *, cancel_futures=False):
        if cancel_futures:
            for future in self.futures:
                future.cancel()


def test_an_error_cancels_the_fits_still_waiting(data, monkeypatch):
    pools = []

    class Pool(Stalled):
        def __init__(self, **options):
            super().__init__()
            pools.append(self)

    monkeypatch.setattr(parallel, "ProcessPoolExecutor", Pool)
    block = build_blocks(data)[-1]
    requests = [("job", block, HYPER)] * 4
    with pytest.raises(ValueError, match="broken job"), fitter(2, {}) as fit:
        fit({"job": Recorded()}, data, requests)
    assert [f.cancelled() for f in pools[0].futures] == [False, True, True, True]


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
