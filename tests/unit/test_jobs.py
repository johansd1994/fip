"""Job use cases with fake ports. All data is synthetic."""

import threading
from datetime import UTC, datetime, timedelta

import pytest

from src.application.errors import IdempotencyConflict, ResourceNotFound
from src.application.jobs import (
    MAX_ATTEMPTS,
    Claim,
    EnqueueJob,
    GetJob,
    Job,
    JobState,
    JobType,
    RunNextJob,
    neutral_code,
)

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
JOB_ID = "00000000-0000-0000-0000-000000000001"
LEASE = timedelta(seconds=60)


def job(job_type=JobType.REFRESH_METRICS):
    return Job(JOB_ID, job_type, JobState.QUEUED, 0, NOW, NOW, None, None, None)


class Queue:
    def __init__(self):
        self.jobs = {}

    def add(self, key, job_type):
        return self.jobs.setdefault(key, job(job_type))

    def job(self, job_id):
        return next((j for j in self.jobs.values() if j.id == job_id), None)


class Leases:
    def __init__(self, job_type=JobType.REFRESH_METRICS):
        self.pending = [Claim(JOB_ID, job_type, 1, "token")]
        self.abandoned = []
        self.renewed = threading.Event()
        self.ended = []
        self.holds = True

    def close_abandoned(self):
        return self.abandoned.pop() if self.abandoned else None

    def claim(self, lease):
        return self.pending.pop() if self.pending else None

    def renew(self, claim, lease):
        self.renewed.set()
        return self.holds

    def succeed(self, claim):
        self.ended.append(("succeeded", claim.job_id))
        return self.holds

    def fail(self, claim, code):
        self.ended.append(("failed", code))
        return JobState.QUEUED if self.holds else None


def runner(leases, action, heartbeat=timedelta(seconds=30)):
    handlers = {kind: action for kind in JobType}
    return RunNextJob(leases, handlers, LEASE, heartbeat)


def test_the_limit_is_three_attempts():
    assert MAX_ATTEMPTS == 3
    assert [kind.value for kind in JobType] == ["refresh_metrics", "build_features"]


def test_the_same_key_returns_the_same_job():
    queue = Queue()
    first = EnqueueJob(queue).execute("key-00001", JobType.REFRESH_METRICS)
    assert EnqueueJob(queue).execute("key-00001", JobType.REFRESH_METRICS) == first


def test_the_same_key_for_another_type_is_a_conflict():
    queue = Queue()
    EnqueueJob(queue).execute("key-00001", JobType.REFRESH_METRICS)
    with pytest.raises(IdempotencyConflict):
        EnqueueJob(queue).execute("key-00001", JobType.BUILD_FEATURES)


def test_an_unknown_job_is_not_found():
    with pytest.raises(ResourceNotFound):
        GetJob(Queue()).execute(JOB_ID)


def test_only_the_handler_of_the_claimed_type_runs():
    leases, ran = Leases(JobType.BUILD_FEATURES), []
    handlers = {kind: (lambda kind=kind: ran.append(kind)) for kind in JobType}
    outcome = RunNextJob(leases, handlers, LEASE, LEASE).execute()
    assert ran == [JobType.BUILD_FEATURES]
    assert leases.ended == [("succeeded", JOB_ID)]
    assert (outcome.state, outcome.error_code) == (JobState.SUCCEEDED, None)


def test_nothing_to_claim():
    leases = Leases()
    leases.pending.clear()
    assert runner(leases, lambda: None).execute() is None


def test_a_job_abandoned_for_the_last_time_is_reported_as_failed():
    leases, ran = Leases(), []
    leases.abandoned = [Claim("other", JobType.BUILD_FEATURES, 3, "old")]
    work = runner(leases, lambda: ran.append(1))
    closed = work.execute()
    assert (closed.job_id, closed.state) == ("other", JobState.FAILED)
    assert closed.error_code == "LeaseExpired" and not ran
    assert work.execute().state is JobState.SUCCEEDED and ran


def test_a_failure_stores_the_class_name_and_never_the_message():
    class SyntheticFailure(Exception):
        pass

    def fail():
        raise SyntheticFailure("postgresql://fip:synthetic-secret@10.0.0.1/football")

    leases = Leases()
    outcome = runner(leases, fail).execute()
    assert leases.ended == [("failed", "SyntheticFailure")]
    assert outcome.state is JobState.QUEUED
    assert "secret" not in repr(outcome)


@pytest.mark.parametrize("name", ["<lambda>", "a b", "x" * 65, "_hidden", "Ñandú"])
def test_an_odd_class_name_becomes_a_neutral_code(name):
    assert neutral_code(type(name, (Exception,), {})()) == "JobError"


def test_the_lease_is_renewed_while_the_job_runs():
    leases = Leases()

    def action():
        assert leases.renewed.wait(5), "never renewed"

    runner(leases, action, timedelta(milliseconds=5)).execute()
    assert leases.ended == [("succeeded", JOB_ID)]
    assert not [t for t in threading.enumerate() if t.name == "job-heartbeat"]


def test_a_failed_renewal_does_not_stop_the_heartbeat():
    class Flaky(Leases):
        calls = 0

        def renew(self, claim, lease):
            self.calls += 1
            if self.calls == 1:
                raise ConnectionError("synthetic")
            return super().renew(claim, lease)

    leases = Flaky()
    runner(leases, lambda: leases.renewed.wait(5), timedelta(milliseconds=5)).execute()
    assert leases.renewed.is_set() and leases.ended


@pytest.mark.parametrize("fails", [False, True])
def test_a_worker_that_lost_its_lease_reports_it(fails):
    def action():
        if fails:
            raise ValueError

    leases = Leases()
    leases.holds = False
    assert runner(leases, action).execute().state is None
