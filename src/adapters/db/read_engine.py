"""The API's engine: bounded, read-only and silent about why it failed."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, create_engine
from sqlalchemy.exc import (
    InterfaceError,
    OperationalError,
    ProgrammingError,
    TimeoutError,
)

from src.adapters.db.eda_queries import read_only
from src.application.errors import DataUnavailable

CONNECT_TIMEOUT_SECONDS = 3
STATEMENT_TIMEOUT_MS = 5000


def create_read_engine(
    database_url: str, statement_timeout_ms: int = STATEMENT_TIMEOUT_MS
) -> Engine:
    return create_engine(
        database_url,
        pool_size=5,
        max_overflow=5,
        pool_timeout=5,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "options": f"-c statement_timeout={statement_timeout_ms} -c timezone=UTC",
        },
    )


@contextmanager
def unavailable_as_error() -> Iterator[None]:
    """The failures that mean the database cannot answer, as DataUnavailable.

    OperationalError also covers a statement cancelled by its timeout.
    """
    try:
        yield
    except (OperationalError, InterfaceError, TimeoutError) as error:
        raise DataUnavailable from error
    except ProgrammingError as error:
        # Undefined table or column: the database is behind the code's migrations.
        if getattr(error.orig, "sqlstate", None) not in ("42P01", "42703"):
            raise
        raise DataUnavailable from error


@contextmanager
def snapshot(engine: Engine) -> Iterator[Connection]:
    """One REPEATABLE READ, read-only transaction for all the queries of an answer."""
    with unavailable_as_error(), read_only(engine) as connection:
        yield connection
