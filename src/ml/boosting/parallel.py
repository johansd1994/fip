"""Independent boosting fits in parallel processes.

Each fit is single-threaded and depends only on its own arrays, and results come
back in the order requested: neither the worker count nor the completion order
can change them.
"""

import os
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import Executor, ProcessPoolExecutor
from contextlib import contextmanager
from multiprocessing import get_context
from time import perf_counter

from src.ml.baselines.contract import Data, Model, NotConverged, Params
from src.ml.boosting.models import Job
from src.ml.evaluation.walk import Fitter, Request

MAX_WORKERS = 8


def _timed(job: Job) -> tuple[Params, float]:
    start = perf_counter()
    train, arguments = job
    return train(*arguments), perf_counter() - start


def _fitter(executor: Executor | None, seconds: dict[str, float]) -> Fitter:
    def fit(
        models: Mapping[str, Model], data: Data, requests: Sequence[Request]
    ) -> list[Params]:
        found: list = []  # parameters, or a future, per request
        for name, block, hyper in requests:
            model, start = models[name], perf_counter()
            try:
                if not hasattr(model, "job"):  # the baselines are cheap
                    found.append(model.fit(data.matches, block.targets, hyper))
                else:
                    job = model.job(data.matches, block.targets, hyper)
                    found.append(
                        executor.submit(_timed, job) if executor else _timed(job)
                    )
                    continue
            except NotConverged as error:
                found.append({"fallback": str(error)})
            seconds[name] = seconds.get(name, 0.0) + perf_counter() - start
        for i, (name, _, _) in enumerate(requests):
            if not isinstance(found[i], dict):
                pending = found[i]
                params, spent = pending.result() if executor else pending
                found[i] = params
                seconds[name] = seconds.get(name, 0.0) + spent
        return found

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
