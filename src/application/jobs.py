"""Durable local jobs: what can be asked for and how a worker runs it.

A fixed set of types without parameters: nothing a caller sends chooses a file,
an address or a command. None of them calls a data provider.
"""

import logging
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol

from src.application.errors import IdempotencyConflict, ResourceNotFound

MAX_ATTEMPTS = 3
LEASE = timedelta(seconds=60)
HEARTBEAT = timedelta(seconds=15)
ABANDONED = "LeaseExpired"

logger = logging.getLogger(__name__)

# An error is kept as a class name. A message can quote SQL, paths or URLs.
_NEUTRAL = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")


class JobType(StrEnum):
    REFRESH_METRICS = "refresh_metrics"
    BUILD_FEATURES = "build_features"


class JobState(StrEnum):
    QUEUED = "queued"  # also between a failed attempt and the next one
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True)
class Job:
    id: str
    type: JobType
    state: JobState
    attempts: int
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None  # of the latest attempt
    finished_at: datetime | None
    error_code: str | None  # of the latest failed attempt


@dataclass(frozen=True)
class Claim:
    job_id: str
    type: JobType
    attempts: int
    token: str  # only the holder of the current one can write the result


class JobQueue(Protocol):
    def add(self, key: str, job_type: JobType) -> Job:
        """A new job, or the one already stored under this key, whatever its type."""
        ...


class JobReader(Protocol):
    def job(self, job_id: str) -> Job | None: ...


class JobLeases(Protocol):
    def close_abandoned(self) -> Claim | None:
        """Fail one job whose lease ran out in its last attempt."""
        ...

    def claim(self, lease: timedelta) -> Claim | None:
        """The oldest job that is queued or whose lease ran out, for one worker."""
        ...

    def renew(self, claim: Claim, lease: timedelta) -> bool: ...

    def succeed(self, claim: Claim) -> bool:
        """False when the claim is no longer the current one: nothing is written."""
        ...

    def fail(self, claim: Claim, code: str) -> JobState | None:
        """Queued again while attempts remain. None when the claim was lost."""
        ...


class EnqueueJob:
    def __init__(self, queue: JobQueue) -> None:
        self._queue = queue

    def execute(self, key: str, job_type: JobType) -> Job:
        job = self._queue.add(key, job_type)
        if job.type != job_type:
            raise IdempotencyConflict
        return job


class GetJob:
    def __init__(self, reader: JobReader) -> None:
        self._reader = reader

    def execute(self, job_id: str) -> Job:
        job = self._reader.job(job_id)
        if job is None:
            raise ResourceNotFound
        return job


@dataclass(frozen=True)
class Outcome:
    job_id: str
    type: JobType
    attempts: int
    state: JobState | None  # None: the lease was lost and nothing was recorded
    error_code: str | None


def neutral_code(error: BaseException) -> str:
    name = type(error).__name__
    return name if _NEUTRAL.fullmatch(name) else "JobError"


class RunNextJob:
    """One attempt at one job, keeping its lease alive while it runs."""

    def __init__(
        self,
        leases: JobLeases,
        handlers: Mapping[JobType, Callable[[], object]],
        lease: timedelta = LEASE,
        heartbeat: timedelta = HEARTBEAT,
    ) -> None:
        self._leases = leases
        self._handlers = handlers
        self._lease = lease
        self._heartbeat = heartbeat

    def execute(self) -> Outcome | None:
        dead = self._leases.close_abandoned()
        if dead is not None:
            return Outcome(
                dead.job_id, dead.type, dead.attempts, JobState.FAILED, ABANDONED
            )
        claim = self._leases.claim(self._lease)
        if claim is None:
            return None
        code = self._attempt(claim)
        if code is None:
            state = JobState.SUCCEEDED if self._leases.succeed(claim) else None
        else:
            state = self._leases.fail(claim, code)
        return Outcome(claim.job_id, claim.type, claim.attempts, state, code)

    def _attempt(self, claim: Claim) -> str | None:
        stopped = threading.Event()
        heartbeat = threading.Thread(
            target=self._keep_lease,
            args=(claim, stopped),
            name="job-heartbeat",
            daemon=True,
        )
        heartbeat.start()
        try:
            self._handlers[claim.type]()
        except Exception as error:
            return neutral_code(error)
        finally:
            stopped.set()
            heartbeat.join()
        return None

    def _keep_lease(self, claim: Claim, stopped: threading.Event) -> None:
        while not stopped.wait(self._heartbeat.total_seconds()):
            try:
                self._leases.renew(claim, self._lease)
            except Exception as error:
                # The next beat tries again; the token still protects the result.
                logger.warning("lease not renewed: %s", neutral_code(error))
