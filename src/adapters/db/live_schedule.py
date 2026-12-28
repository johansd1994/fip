"""What the live planner reads from the database, and the worker's heartbeat."""

from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import Engine, RowMapping, text

from src.adapters.providers.api_football import DATE_ENDPOINT
from src.application.live_worker import WorkerStatus, date_command
from src.domain.fixtures import FINISHED_STATUSES
from src.domain.live_plan import DateHistory, WatchedMatch

# LATERAL so that only these fixtures' observations are read from the view.
_MATCHES = """
SELECT r.kickoff_at, r.status, r.observed_at AS calendar_at,
    s.status AS live_status, s.observed_at AS live_at, s.changed_at
FROM silver.fixture_external_ids e
JOIN silver.current_fixture_revisions r USING (fixture_id)
LEFT JOIN LATERAL (
    SELECT status, observed_at, changed_at FROM silver.current_live_states c
    WHERE c.fixture_id = e.fixture_id
) s ON true
WHERE e.provider = :provider AND r.kickoff_at >= :since AND r.kickoff_at < :until
ORDER BY r.kickoff_at, e.fixture_id
"""
# Every answer is observed in bronze, even one that repeats the content before.
_SUCCESSES = """
SELECT canonical_params->>'date' AS day, observed_at AS at
FROM bronze.raw_observations
WHERE provider = :provider AND endpoint = :endpoint
    AND canonical_params->>'date' = ANY(:days)
ORDER BY observed_at
"""
_FAILURES = """
SELECT command, started_at AS at FROM metadata.ingestion_runs
WHERE provider = :provider AND state = 'failed' AND command = ANY(:commands)
ORDER BY started_at
"""
_REPORT = """
INSERT INTO metadata.live_worker AS w (heartbeat_at, state, interval_seconds,
    next_poll_at, error_code)
VALUES (:heartbeat_at, :state, :interval_seconds, :next_poll_at, :error_code)
ON CONFLICT (singleton) DO UPDATE SET heartbeat_at = excluded.heartbeat_at,
    state = excluded.state, interval_seconds = excluded.interval_seconds,
    next_poll_at = excluded.next_poll_at, error_code = excluded.error_code
"""


def _watched(row: RowMapping) -> WatchedMatch:
    """The newer of the calendar and the live state says how the match is."""
    live = row["live_at"] is not None and row["live_at"] > row["calendar_at"]
    status = row["live_status"] if live else row["status"]
    finished = row["live_status"] in FINISHED_STATUSES
    return WatchedMatch(
        row["kickoff_at"],
        status,
        finished_at=row["changed_at"] if finished else None,
        confirmed=row["status"] in FINISHED_STATUSES,
    )


class PostgresLiveSchedule:
    def __init__(self, engine: Engine, provider: str) -> None:
        self._engine = engine
        self._provider = provider

    def matches(self, since: datetime, until: datetime) -> list[WatchedMatch]:
        params = {"provider": self._provider, "since": since, "until": until}
        with self._engine.connect() as connection:
            found = connection.execute(text(_MATCHES), params).mappings()
            return [_watched(row) for row in found]

    def history(self, days: Sequence[date]) -> dict[date, DateHistory]:
        """Only the dates something was asked for."""
        commands = {date_command(day): day for day in days}
        params = {
            "provider": self._provider,
            "endpoint": DATE_ENDPOINT,
            "days": [day.isoformat() for day in days],
            "commands": list(commands),
        }
        successes: dict[date, list[datetime]] = {}
        failures: dict[date, list[datetime]] = {}
        with self._engine.connect() as connection:
            for day, at in connection.execute(text(_SUCCESSES), params):
                successes.setdefault(date.fromisoformat(day), []).append(at)
            for command, at in connection.execute(text(_FAILURES), params):
                failures.setdefault(commands[command], []).append(at)
        return {
            day: DateHistory(
                tuple(successes.get(day, ())), tuple(failures.get(day, ()))
            )
            for day in successes.keys() | failures.keys()
        }

    def report(self, status: WorkerStatus) -> None:
        interval = status.interval
        with self._engine.begin() as connection:
            connection.execute(
                text(_REPORT),
                {
                    "heartbeat_at": status.heartbeat_at,
                    "state": status.state.value,
                    "interval_seconds": (
                        None if interval is None else round(interval.total_seconds())
                    ),
                    "next_poll_at": status.next_poll_at,
                    "error_code": status.error_code,
                },
            )
