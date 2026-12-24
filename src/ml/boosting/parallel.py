"""Independent boosting fits in parallel processes.

Each fit is single-threaded and depends only on its own arrays, and results come
back in the order requested: neither the worker count nor the completion order
can change them.
"""

import os
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import Executor, Future, ProcessPoolExecutor
from contextlib import contextmanager
from multiprocessing import get_context
from time import perf_counter

from src.ml.baselines.contract import Data, Model, NotConverged, Params
from src.ml.boosting.models import Job
from src.ml.evaluation.walk import Fitter, Request

MAX_WORKERS = 8


def _timed(job: Job) -> tuple[Params, float]:
    """Run one job, here or in a worker: a refusal is a result, not an error."""
    start = perf_counter()
    train, arguments = job
    try:
        params = train(*arguments)
    except NotConverged as error:
        params = {"fallback": str(error)}
    return params, perf_counter() - start


def _fitter(executor: Executor | None, seconds: dict[str, float]) -> Fitter:
    def fit(
        models: Mapping[str, Model], data: Data, requests: Sequence[Request]
    ) -> list[Params]:
        done: dict[int, Params] = {}  # by position in `requests`
        pending: dict[int, Future[tuple[Params, float]]] = {}

        def spend(name: str, spent: float) -> None:
            seconds[name] = seconds.get(name, 0.0) + spent

        for i, (name, block, hyper) in enumerate(requests):
            model, start = models[name], perf_counter()
            try:
                if not hasattr(model, "job"):  # the baselines are cheap
                    done[i] = model.fit(data.matches, block.targets, hyper)
                else:
                    job = model.job(data.matches, block.targets, hyper)
                    if executor:
                        pending[i] = executor.submit(_timed, job)
                    else:
                        done[i], spent = _timed(job)
                        spend(name, spent)
                    continue
            except NotConverged as error:
                done[i] = {"fallback": str(error)}
            spend(name, perf_counter() - start)
        for i, future in pending.items():
            done[i], spent = future.result()
            spend(requests[i][0], spent)
        return [done[i] for i in range(len(requests))]

    return fit


@contextmanager
def fitter(workers: int | None, seconds: dict[str, float]) -> Iterator[Fitter]:
    """Adds the fit seconds of each model to `seconds`."""
    workers = workers or min(MAX_WORKERS, os.cpu_count() or 1)
    if workers <= 1:
        yield _fitter(None, seconds)
        return
    # Forking after the libraries started their threads can hang, so never fork.
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=get_context("spawn")
    ) as executor:
        try:
            yield _fitter(executor, seconds)
        except BaseException:
            executor.shutdown(wait=False, cancel_futures=True)
            raise
