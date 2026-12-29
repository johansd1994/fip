"""What a calculation reads, and ml.upcoming_predictions: insert only."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import groupby

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from src.adapters.db.eda_queries import read_only
from src.adapters.db.feature_store import read_inputs, silver_locked
from src.adapters.db.model_registry import stored_versions
from src.analytics.cohort import COHORT, fitting_cohort
from src.application.ports import (
    UpcomingCandidate,
    UpcomingInputs,
    UpcomingPrediction,
)
from src.application.queries.common import CLOSED_STATUSES
from src.domain.fixtures import FINISHED_STATUSES, Stage
from src.domain.upcoming import (
    FIRST_SEASON,
    HORIZON,
    REPORTED_AFTER_KICKOFF,
    RESULT_OVERDUE_AFTER,
    SCHEDULED,
    season_of,
)

_LEAGUE_FIXTURES = """
silver.fixtures f
JOIN silver.seasons s ON s.season_id = f.season_id
JOIN silver.league_external_ids e
    ON e.league_id = s.league_id AND e.provider = :provider
JOIN silver.current_fixture_revisions r ON r.fixture_id = f.fixture_id
"""
_CANDIDATES = f"""
SELECT f.fixture_id, e.external_id AS league, r.stage, r.status,
    r.ft_home IS NOT NULL AS has_score, r.kickoff_at AS kickoff,
    f.home_team_id AS home, f.away_team_id AS away,
    h.name AS home_name, a.name AS away_name
FROM {_LEAGUE_FIXTURES}
JOIN silver.teams h ON h.team_id = f.home_team_id
JOIN silver.teams a ON a.team_id = f.away_team_id
WHERE e.external_id = ANY(:leagues)
    AND r.kickoff_at > :since AND r.kickoff_at <= :until
    AND (r.kickoff_at > :instant OR r.status <> ALL(:finished))
"""
# A postponed match is known to be unplayed: it is not missing data.
_OVERDUE = f"""
SELECT DISTINCT e.external_id
FROM {_LEAGUE_FIXTURES}
WHERE e.external_id = ANY(:leagues) AND s.label = ANY(:seasons)
    AND r.stage = :stage AND r.status <> ALL(:settled)
    AND r.kickoff_at < :overdue
"""
_CURRENT = """
SELECT status, kickoff_at, ft_home IS NOT NULL AS has_score,
    kickoff_at > clock_timestamp() AS ahead
FROM silver.current_fixture_revisions WHERE fixture_id = :fixture
"""
_COLUMNS = (
    "fixture_id",
    "version_id",
    "computed_at",
    "kickoff_at",
    "p_home",
    "p_draw",
    "p_away",
    "base_home",
    "base_draw",
    "base_away",
    "expected_home",
    "expected_away",
    "rho",
    "score_matrix",
    "tail",
    "trained_through",
    "trained_matches",
    "inputs_sha256",
    "code_revision",
    "warnings",
)
_INSERT = (
    f"INSERT INTO ml.upcoming_predictions ({', '.join(_COLUMNS)}) VALUES ("
    + ", ".join(
        "CAST(:score_matrix AS jsonb)" if c == "score_matrix" else f":{c}"
        for c in _COLUMNS
    )
    + ")"
)
_LATE = "upcoming_published_before_kickoff"


class PostgresUpcomingSource:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def read(self) -> UpcomingInputs:
        with read_only(self._engine) as connection:
            # First, so nothing read can be newer than the instant claims.
            instant = connection.execute(text("SELECT clock_timestamp()")).scalar_one()
            return _read(connection, instant.astimezone(UTC))


def _read(connection: Connection, instant: datetime) -> UpcomingInputs:
    # The week ahead may already belong to the season that starts on 1 July.
    cohort = fitting_cohort(FIRST_SEASON, season_of(instant + HORIZON))
    inputs = read_inputs(connection, cohort=cohort)
    params = {
        "provider": cohort.provider,
        "leagues": [c.external_id for c in COHORT.competitions if not c.cup],
        "seasons": list(cohort.open_seasons),
        "instant": instant,
        "since": instant - REPORTED_AFTER_KICKOFF,
        "until": instant + HORIZON,
        "overdue": instant - RESULT_OVERDUE_AFTER,
        "stage": Stage.REGULAR_SEASON.value,
        "finished": sorted(FINISHED_STATUSES),
        "settled": sorted(CLOSED_STATUSES | {"PST"}),
    }
    candidates = [
        UpcomingCandidate(**{**row, "kickoff": row["kickoff"].astimezone(UTC)})
        for row in connection.execute(text(_CANDIDATES), params).mappings()
    ]
    overdue = connection.execute(text(_OVERDUE), params).scalars()
    return UpcomingInputs(
        instant=instant,
        revisions=[r for r in inputs.revisions if r.available_at <= instant],
        calendar=inputs.calendar,
        requests=inputs.requests,
        candidates=candidates,
        overdue_leagues=frozenset(overdue),
        versions=stored_versions(connection),
    )


def _record(row: UpcomingPrediction) -> dict:
    home, away = row.expected_goals or (None, None)
    matrix = None if row.matrix is None else json.dumps(row.matrix, allow_nan=False)
    return {
        **{c: getattr(row, c) for c in _COLUMNS if hasattr(row, c)},
        **dict(zip(("p_home", "p_draw", "p_away"), row.probabilities, strict=True)),
        **dict(zip(("base_home", "base_draw", "base_away"), row.baseline, strict=True)),
        "expected_home": home,
        "expected_away": away,
        "score_matrix": matrix,
        "warnings": list(row.warnings),
    }


def _refusal(connection: Connection, row: UpcomingPrediction) -> str | None:
    """Why this fixture is no longer the one that was predicted."""
    found = connection.execute(text(_CURRENT), {"fixture": row.fixture_id}).one()
    if found.has_score:
        return "has_result"
    if found.status != SCHEDULED:
        return "not_scheduled"
    if found.kickoff_at != row.kickoff_at:
        return "rescheduled"
    return None if found.ahead else "already_started"


def _insert(connection: Connection, rows: list[UpcomingPrediction]) -> str | None:
    """Both versions of one fixture, or neither."""
    savepoint = connection.begin_nested()
    try:
        connection.execute(text(_INSERT), [_record(r) for r in rows])
    except IntegrityError as error:
        savepoint.rollback()
        if error.orig.diag.constraint_name != _LATE:  # type: ignore[union-attr]
            raise
        return "already_started"
    savepoint.commit()
    return None


class PostgresUpcomingStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def append(self, rows: Sequence[UpcomingPrediction]) -> dict[int, str]:
        refused = {}
        ordered = sorted(rows, key=lambda r: (r.fixture_id, r.version_id))
        # The silver lock: no import can move a match between check and insert.
        with silver_locked(self._engine) as connection:
            for fixture_id, group in groupby(ordered, key=lambda r: r.fixture_id):
                found = list(group)
                reason = _refusal(connection, found[0]) or _insert(connection, found)
                if reason:
                    refused[fixture_id] = reason
        return refused
