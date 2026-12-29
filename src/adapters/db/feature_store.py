"""What the features read, as of when, and gold.match_features.

Sealing lives here too: every query that returns results selects the readable
seasons of the cohort by allow list. Those are the open ones unless the caller
passes an Opening, which only the final evaluation creates.
"""

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, text

from src.adapters.db.gold_store import SOURCE_COLUMNS, SOURCE_SQL, source_params
from src.adapters.db.silver_common import SILVER_LOCK_KEY, execute_many
from src.analytics.cohort import COHORT, METRIC_VERSION, Cohort, Group, Opening
from src.domain.features import FeatureRequest, FeatureRow, ResultRevision

_READABLE = """
SELECT f.fixture_id, f.home_team_id, f.away_team_id,
    l.external_id AS league, s.label AS season
FROM silver.fixtures f
JOIN silver.seasons s USING (season_id)
JOIN silver.league_external_ids l
    ON l.league_id = s.league_id AND l.provider = :provider
WHERE l.external_id = ANY(:competitions) AND s.label = ANY(:readable_seasons)
"""

_REVISIONS = f"""
SELECT o.*, r.kickoff_at, r.status, r.stage, r.ft_home, r.ft_away,
    r.available_at, r.payload_id, r.revision_no
FROM ({_READABLE}) o
JOIN silver.fixture_revisions r USING (fixture_id)
ORDER BY o.fixture_id, r.available_at, r.payload_id, r.revision_no
"""

_CURRENT = f"""
SELECT o.*, r.kickoff_at, r.stage
FROM ({_READABLE}) o
JOIN silver.current_fixture_revisions r USING (fixture_id)
ORDER BY r.kickoff_at, o.fixture_id
"""

_READABLE_IDS = f"SELECT fixture_id FROM ({_READABLE}) o"

_LABELS = f"""
SELECT h.fixture_id, h.goals_for AS home, h.goals_against AS away
FROM gold.team_match_metrics h
WHERE h.is_home AND h.metric_version = :version AND h.fixture_id IN ({_READABLE_IDS})
"""

_FRESH = f"""
SELECT {SOURCE_COLUMNS} FROM ({SOURCE_SQL}) n WHERE fixture_id IN ({_READABLE_IDS})
"""
_STORED = f"""
SELECT {SOURCE_COLUMNS} FROM gold.team_match_metrics
WHERE metric_version = :version AND fixture_id IN ({_READABLE_IDS})
"""
_METRICS_DIFFERENCES = f"""
SELECT (SELECT count(*) FROM ({_FRESH} EXCEPT {_STORED}) d)
    + (SELECT count(*) FROM ({_STORED} EXCEPT {_FRESH}) d)
"""


@dataclass(frozen=True)
class Snapshot:
    snapshot_no: int
    cutoff: datetime
    input_hash: str
    values: dict[str, Any]

    def matches(self, row: FeatureRow) -> bool:
        return (self.cutoff, self.input_hash, self.values) == (
            row.cutoff,
            row.input_hash,
            row.values,
        )


@dataclass(frozen=True)
class Stored:
    revisions: list[ResultRevision]
    calendar: dict[tuple[str, str], frozenset[int]]
    requests: list[FeatureRequest]


def _params(opening: Opening | None = None, cohort: Cohort = COHORT) -> dict:
    return source_params() | {
        "version": METRIC_VERSION,
        "competitions": [c.external_id for c in cohort.competitions],
        "readable_seasons": list(cohort.readable(opening)),
    }


def _group(row: Any, cohort: Cohort = COHORT) -> Group:
    return cohort.group(row["league"], row["stage"])


def read_inputs(
    connection: Connection,
    opening: Opening | None = None,
    *,
    cohort: Cohort = COHORT,
) -> Stored:
    params = _params(opening, cohort)
    revisions = [
        ResultRevision(
            fixture_id=row["fixture_id"],
            league=row["league"],
            season=row["season"],
            home=row["home_team_id"],
            away=row["away_team_id"],
            kickoff=row["kickoff_at"].astimezone(UTC),
            status=row["status"],
            goals_home=row["ft_home"],
            goals_away=row["ft_away"],
            available_at=row["available_at"].astimezone(UTC),
            sequence=(str(row["payload_id"]), row["revision_no"]),
            counts_for_form=_group(row, cohort) is Group.MAIN,
        )
        for row in connection.execute(text(_REVISIONS), params).mappings()
    ]
    teams: dict[tuple[str, str], set[int]] = {}
    requests = []
    for row in connection.execute(text(_CURRENT), params).mappings():
        if _group(row, cohort) is not Group.MAIN:
            continue
        home, away = row["home_team_id"], row["away_team_id"]
        teams.setdefault((row["league"], row["season"]), set()).update((home, away))
        requests.append(
            FeatureRequest(
                row["fixture_id"],
                home,
                away,
                row["league"],
                row["season"],
                row["kickoff_at"].astimezone(UTC),
            )
        )
    calendar = {key: frozenset(value) for key, value in teams.items()}
    return Stored(revisions, calendar, requests)


def read_labels(
    connection: Connection, opening: Opening | None = None
) -> dict[int, tuple[int, int]]:
    """90-minute goals of the readable seasons. Never a feature."""
    found = connection.execute(text(_LABELS), _params(opening))
    return {fixture: (home, away) for fixture, home, away in found}


def metrics_differences(connection: Connection, opening: Opening | None = None) -> int:
    """Readable-season metric rows that no longer agree with silver."""
    found = connection.execute(text(_METRICS_DIFFERENCES), _params(opening))
    return found.scalar_one()


def current_snapshots(
    connection: Connection, version: str, fixtures: Sequence[int]
) -> dict[int, Snapshot]:
    found = connection.execute(
        text(
            'SELECT fixture_id, snapshot_no, cutoff, input_hash, "values" '
            "FROM gold.current_match_features "
            "WHERE feature_version = :version AND fixture_id = ANY(:ids)"
        ),
        {"version": version, "ids": list(fixtures)},
    )
    return {
        fixture: Snapshot(number, cutoff.astimezone(UTC), input_hash, values)
        for fixture, number, cutoff, input_hash, values in found
    }


@contextmanager
def silver_locked(engine: Engine) -> Iterator[Connection]:
    """Silver writers hold the same lock, so reads and writes see one silver."""
    with (
        engine.connect().execution_options(
            isolation_level="READ COMMITTED"
        ) as connection,
        connection.begin(),
    ):
        connection.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": SILVER_LOCK_KEY}
        )
        yield connection


def append_snapshots(
    connection: Connection, version: str, rows: Sequence[FeatureRow]
) -> int:
    """Add a snapshot where the latest one differs. Nothing is rewritten."""
    latest = current_snapshots(connection, version, [r.fixture_id for r in rows])
    new = []
    for row in rows:
        previous = latest.get(row.fixture_id)
        if previous and previous.matches(row):
            continue
        new.append(
            {
                "fixture_id": row.fixture_id,
                "version": version,
                "snapshot_no": previous.snapshot_no + 1 if previous else 1,
                "cutoff": row.cutoff,
                "input_hash": row.input_hash,
                "payload": json.dumps(row.values, allow_nan=False),
            }
        )
    execute_many(
        connection,
        text(
            "INSERT INTO gold.match_features (fixture_id, feature_version, "
            'snapshot_no, cutoff, input_hash, "values", computed_at) VALUES ('
            ":fixture_id, :version, :snapshot_no, :cutoff, :input_hash, "
            "CAST(:payload AS jsonb), now())"
        ),
        new,
    )
    return len(new)
