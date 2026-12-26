"""metadata.jobs: enqueueing, reading and the leases of the workers.

Every time comes from the database clock, so workers cannot disagree about when a
lease runs out.
"""

from datetime import timedelta
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, text

from src.adapters.db.read_engine import (
    CONNECT_TIMEOUT_SECONDS,
    STATEMENT_TIMEOUT_MS,
    snapshot,
    unavailable_as_error,
)
from src.application.jobs import ABANDONED, MAX_ATTEMPTS, Claim, Job, JobState, JobType

_JOB = """
SELECT job_id::text, job_type, state, attempts, created_at, updated_at,
    started_at, finished_at, error_code
FROM metadata.jobs
"""
_BY_ID = f"{_JOB} WHERE job_id = CAST(:value AS uuid)"
_BY_KEY = f"{_JOB} WHERE idempotency_key = :value"

# A concurrent insert of the same key is waited for, then ignored.
_ADD = """
INSERT INTO metadata.jobs (job_type, idempotency_key) VALUES (:type, :key)
ON CONFLICT (idempotency_key) DO NOTHING
"""

_GIVE_UP = """
UPDATE metadata.jobs SET state = 'failed', error_code = :code,
    lease_token = NULL, lease_until = NULL,
    finished_at = clock_timestamp(), updated_at = clock_timestamp()
WHERE job_id = (
    SELECT job_id FROM metadata.jobs
    WHERE state = 'running' AND lease_until < clock_timestamp() AND attempts >= :max
    ORDER BY created_at, job_id
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
RETURNING job_id::text, job_type, attempts
"""

# SKIP LOCKED: a row another worker is claiming is passed over, not waited for.
_CLAIM = """
UPDATE metadata.jobs SET state = 'running', attempts = attempts + 1,
    lease_token = gen_random_uuid(), lease_until = clock_timestamp() + :lease,
    started_at = clock_timestamp(), updated_at = clock_timestamp()
WHERE job_id = (
    SELECT job_id FROM metadata.jobs
    WHERE attempts < :max AND (state = 'queued'
        OR (state = 'running' AND lease_until < clock_timestamp()))
    ORDER BY created_at, job_id
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
RETURNING job_id::text, job_type, attempts, lease_token::text
"""

# The token changes with every claim: a worker that lost its job matches nothing.
_HELD = """
WHERE job_id = CAST(:id AS uuid) AND state = 'running'
    AND lease_token = CAST(:token AS uuid)
"""
_UNFINISHED = """
SELECT EXISTS (SELECT 1 FROM metadata.jobs WHERE state IN ('queued', 'running'))
"""
_RENEW = f"""
UPDATE metadata.jobs SET lease_until = clock_timestamp() + :lease,
    updated_at = clock_timestamp()
{_HELD}
"""
_SUCCEED = f"""
UPDATE metadata.jobs SET state = 'succeeded', error_code = NULL,
    lease_token = NULL, lease_until = NULL,
    finished_at = clock_timestamp(), updated_at = clock_timestamp()
{_HELD}
"""
_FAIL = f"""
UPDATE metadata.jobs SET
    state = CASE WHEN attempts < :max THEN 'queued' ELSE 'failed' END,
    finished_at = CASE WHEN attempts < :max THEN NULL ELSE clock_timestamp() END,
    error_code = :code, lease_token = NULL, lease_until = NULL,
    updated_at = clock_timestamp()
{_HELD}
RETURNING state
"""


def create_job_engine(database_url: str) -> Engine:
    """The API's only write path, used to enqueue: small and bounded."""
    return create_engine(
        database_url,
        pool_size=2,
        max_overflow=3,
        pool_timeout=5,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "options": f"-c statement_timeout={STATEMENT_TIMEOUT_MS} -c timezone=UTC",
        },
    )


def _job(connection: Connection, statement: str, value: str) -> Job | None:
    row = connection.execute(text(statement), {"value": value}).first()
    if row is None:
        return None
    job_id, job_type, state, *rest = row
    return Job(job_id, JobType(job_type), JobState(state), *rest)


def _held(claim: Claim) -> dict[str, Any]:
    return {"id": claim.job_id, "token": claim.token, "max": MAX_ATTEMPTS}


class PostgresJobStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, key: str, job_type: JobType) -> Job:
        # READ COMMITTED: the read must see the job a concurrent insert committed.
        with unavailable_as_error(), self._engine.begin() as connection:
            connection.execute(text(_ADD), {"type": job_type.value, "key": key})
            found = _job(connection, _BY_KEY, key)
        assert found is not None  # jobs are never deleted
        return found

    def job(self, job_id: str) -> Job | None:
        with snapshot(self._engine) as connection:
            return _job(connection, _BY_ID, job_id)

    def close_abandoned(self) -> Claim | None:
        params = {"max": MAX_ATTEMPTS, "code": ABANDONED}
        with self._engine.begin() as connection:
            row = connection.execute(text(_GIVE_UP), params).first()
        return None if row is None else Claim(row[0], JobType(row[1]), row[2], "")

    def claim(self, lease: timedelta) -> Claim | None:
        params = {"lease": lease, "max": MAX_ATTEMPTS}
        with self._engine.begin() as connection:
            row = connection.execute(text(_CLAIM), params).first()
        if row is None:
            return None
        return Claim(row[0], JobType(row[1]), row[2], row[3])

    def unfinished(self) -> bool:
        """Queued, or held by some worker."""
        with self._engine.connect() as connection:
            return bool(connection.execute(text(_UNFINISHED)).scalar())

    def renew(self, claim: Claim, lease: timedelta) -> bool:
        with self._engine.begin() as connection:
            params = _held(claim) | {"lease": lease}
            return connection.execute(text(_RENEW), params).rowcount == 1

    def succeed(self, claim: Claim) -> bool:
        with self._engine.begin() as connection:
            return connection.execute(text(_SUCCEED), _held(claim)).rowcount == 1

    def fail(self, claim: Claim, code: str) -> JobState | None:
        with self._engine.begin() as connection:
            params = _held(claim) | {"code": code}
            state = connection.execute(text(_FAIL), params).scalar()
        return None if state is None else JobState(state)
