"""The session lock that keeps the live worker single.

It lives on a connection of its own, so the end of the process or the loss of
that connection releases it. Its key differs from the one the live store locks
per transaction (LIVE_LOCK_KEY): both share one space, and the same key would
make the worker wait for itself on its second connection.
"""

import hashlib
from contextlib import suppress

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import SQLAlchemyError

WORKER_LOCK_KEY = int.from_bytes(
    hashlib.sha256(b"live\0worker").digest()[:8], "big", signed=True
)


class PostgresWorkerLock:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._backend: int | None = None

    def acquire(self) -> bool:
        connection = self._engine.connect().execution_options(
            isolation_level="AUTOCOMMIT"
        )
        taken, backend = connection.execute(
            text("SELECT pg_try_advisory_lock(:key), pg_backend_pid()"),
            {"key": WORKER_LOCK_KEY},
        ).one()
        if not taken:
            connection.close()
            return False
        self._connection, self._backend = connection, backend
        return True

    def held(self) -> bool:
        """Once lost, for good: a reconnected session holds nothing."""
        if self._connection is None:
            return False
        try:
            backend = self._connection.execute(text("SELECT pg_backend_pid()")).scalar()
        except SQLAlchemyError:
            backend = None
        if backend != self._backend:
            self.release()
            return False
        return True

    def release(self) -> None:
        connection, self._connection = self._connection, None
        if connection is None:
            return
        # Unlocked first: closing returns before PostgreSQL has freed the lock.
        # A lost connection holds nothing, so its error says nothing new.
        with suppress(SQLAlchemyError):
            connection.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": WORKER_LOCK_KEY}
            )
        # Closed for real: back in the pool it would keep the lock.
        connection.invalidate()
        connection.close()
