"""ml.season_openings and ml.season_opening_results."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace

from sqlalchemy import Connection, Engine, text

from src.application.ports import SeasonOpening

_COLUMNS = (
    "season",
    "reason",
    "code_revision",
    "setup_sha256",
    "champion_version_id",
    "repeat_reason",
)
_INSERT = (
    f"INSERT INTO ml.season_openings ({', '.join(_COLUMNS)}) VALUES ("
    + ", ".join(f":{c}" for c in _COLUMNS)
    + ") RETURNING opening_id, opened_at"
)
_HISTORY = (
    f"SELECT {', '.join(f'o.{c}' for c in _COLUMNS)}, o.opening_id, o.opened_at, "
    "r.content_sha256 FROM ml.season_openings o "
    "LEFT JOIN ml.season_opening_results r USING (opening_id) "
    "WHERE o.season = :season ORDER BY o.opening_id"
)


def _history(connection: Connection, season: str) -> list[SeasonOpening]:
    found = connection.execute(text(_HISTORY), {"season": season})
    return [SeasonOpening(**row) for row in found.mappings()]


class _Transaction:
    def __init__(self, connection: Connection, season: str) -> None:
        self._connection, self._season = connection, season

    def history(self) -> list[SeasonOpening]:
        return _history(self._connection, self._season)

    def record(self, opening: SeasonOpening) -> SeasonOpening:
        row = {c: getattr(opening, c) for c in _COLUMNS}
        found = self._connection.execute(text(_INSERT), row).one()
        return replace(opening, opening_id=found[0], opened_at=found[1])

    def complete(self, opening_id: int, content_sha256: str) -> None:
        self._connection.execute(
            text(
                "INSERT INTO ml.season_opening_results "
                "(opening_id, content_sha256) VALUES (:id, :content)"
            ),
            {"id": opening_id, "content": content_sha256},
        )


class PostgresOpeningLedger:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def locked(self, season: str) -> Iterator[_Transaction]:
        # Each statement must see what the previous holder of the lock committed.
        with (
            self._engine.connect().execution_options(
                isolation_level="READ COMMITTED"
            ) as connection,
            connection.begin(),
        ):
            connection.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                {"key": f"ml.season/{season}"},
            )
            yield _Transaction(connection, season)

    def history(self, season: str) -> list[SeasonOpening]:
        with self._engine.connect() as connection:
            return _history(connection, season)
