"""What the live worker stored, read for the API. Read-only and without bronze
payloads: only the instant of the latest live answer comes from there."""

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import Connection, Engine, RowMapping, text

from src.adapters.db.query_scope import read_scope
from src.adapters.db.read_engine import snapshot
from src.adapters.db.upcoming_queries import counting_rows
from src.adapters.providers.api_football import LIVE_ENDPOINT
from src.analytics.cohort import COHORT
from src.application.errors import ResourceNotFound
from src.application.ports import LEDGER_ACCOUNT
from src.application.queries.fixtures import Ref
from src.application.queries.live import (
    BACKLOG,
    REPLAY_PROVIDER,
    Change,
    InPlay,
    LiveHistory,
    LiveMatchRow,
    LiveSnapshot,
    LiveState,
    Pair,
    QuotaRow,
    Window,
    WorkerRow,
    provider_of,
)
from src.application.queries.upcoming import Outcomes
from src.domain.quota import DAILY_WINDOW, Purpose

_SYNTHETIC = """
SELECT EXISTS (SELECT 1 FROM silver.fixture_external_ids
    WHERE provider = :provider)
"""
_SYNTHETIC_FIXTURE = """
SELECT EXISTS (SELECT 1 FROM silver.fixture_external_ids
    WHERE provider = :provider AND fixture_id = :id)
"""
_WORKER = """
SELECT state, heartbeat_at, interval_seconds, next_poll_at, error_code
FROM metadata.live_worker
"""
_MATCHES = """
SELECT f.fixture_id, r.kickoff_at, r.status, r.observed_at AS calendar_at,
    r.ft_home, r.ft_away, l.league_id, l.name AS league, s.label,
    h.team_id AS home_id, h.name AS home, a.team_id AS away_id, a.name AS away
FROM silver.current_fixture_revisions r
JOIN silver.fixtures f ON f.fixture_id = r.fixture_id
JOIN silver.seasons s ON s.season_id = f.season_id
JOIN silver.leagues l ON l.league_id = s.league_id
JOIN silver.league_external_ids e
    ON e.league_id = s.league_id AND e.provider = :provider
JOIN silver.teams h ON h.team_id = f.home_team_id
JOIN silver.teams a ON a.team_id = f.away_team_id
WHERE e.external_id = ANY(:competitions)
    AND r.kickoff_at >= :since AND r.kickoff_at < :until
    AND EXISTS (SELECT 1 FROM silver.fixture_external_ids x
        WHERE x.fixture_id = f.fixture_id AND x.provider = :provider)
ORDER BY r.kickoff_at, f.fixture_id
"""
# One per state at most is served: the latest stored, whatever its version.
_PREDICTION = """
LEFT JOIN LATERAL (
    SELECT version_id, p_home, p_draw, p_away, unavailable_reason, created_at
    FROM ml.live_predictions
    WHERE state_id = s.state_id
    ORDER BY prediction_id DESC
    LIMIT 1
) p ON true
"""
# In the view, observed_at is the latest observation and changed_at the state's.
_CURRENT = f"""
SELECT s.*, p.* FROM silver.current_live_states s {_PREDICTION}
WHERE s.fixture_id = ANY(:ids)
"""
_HISTORY = f"""
SELECT s.*, p.* FROM silver.live_states s {_PREDICTION}
WHERE s.fixture_id = :id AND s.revision_no > :after
ORDER BY s.revision_no
LIMIT :limit
"""
_CORRECTED = """
SELECT fixture_id FROM silver.live_states
WHERE fixture_id = ANY(:ids) AND score_corrected
"""
_LAST_POLL = """
SELECT max(observed_at) FROM bronze.raw_observations
WHERE provider = :provider AND endpoint = :endpoint
"""
_SEEN = """
SELECT max(observed_at) FROM silver.live_observations WHERE fixture_id = :id
"""
_QUOTA = """
SELECT
    count(*) FILTER (WHERE purpose = :purpose AND attempted_at >= :since),
    count(*) FILTER (WHERE attempted_at >= :since),
    max(blocked_until) FILTER (WHERE blocked_until > :now)
FROM metadata.quota_ledger
WHERE provider = :provider AND account_alias = :account
"""
_HEAD = "SELECT coalesce(max(sequence), 0) FROM metadata.live_changes"
_CHANGES = """
SELECT sequence, fixture_id, change_type FROM metadata.live_changes
WHERE sequence > :after
ORDER BY sequence
"""


def _pair(home: Any, away: Any) -> Pair | None:
    return None if home is None or away is None else Pair(home, away)


def _state(row: RowMapping, observed_at: str) -> LiveState:
    prediction = None
    if row["version_id"] is not None:
        home = row["p_home"]
        prediction = InPlay(
            row["version_id"],
            None if home is None else Outcomes(home, row["p_draw"], row["p_away"]),
            row["unavailable_reason"],
            row["created_at"],
        )
    return LiveState(
        row["revision_no"],
        row["status"],
        row["elapsed"],
        row["extra"],
        _pair(row["home_goals"], row["away_goals"]),
        _pair(row["home_red_cards"], row["away_red_cards"]),
        row[observed_at],
        row["score_corrected"],
        row["minute_regressed"],
        prediction,
    )


def _matches(
    connection: Connection, provider: str, window: Window
) -> list[LiveMatchRow]:
    params = {
        "provider": provider,
        "competitions": [c.external_id for c in COHORT.competitions],
        "since": window.since,
        "until": window.until,
    }
    found = connection.execute(text(_MATCHES), params).mappings().all()
    ids = [row["fixture_id"] for row in found]
    wanted = {"ids": ids}
    states = {
        row["fixture_id"]: row
        for row in connection.execute(text(_CURRENT), wanted).mappings()
    }
    corrected = set(connection.execute(text(_CORRECTED), wanted).scalars())
    pre_match = counting_rows(connection, ids)
    rows = []
    for row in found:
        state = states.get(row["fixture_id"])
        rows.append(
            LiveMatchRow(
                row["fixture_id"],
                row["kickoff_at"],
                Ref(row["league_id"], row["league"]),
                row["label"],
                Ref(row["home_id"], row["home"]),
                Ref(row["away_id"], row["away"]),
                row["status"],
                row["calendar_at"],
                _pair(row["ft_home"], row["ft_away"]),
                None if state is None else _state(state, "changed_at"),
                None if state is None else state["observed_at"],
                row["fixture_id"] in corrected,
                pre_match.get(row["fixture_id"]),
            )
        )
    return rows


class PostgresLiveQueries:
    """LiveQueries."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def live(self, window: Callable[[bool, WorkerRow | None], Window]) -> LiveSnapshot:
        with snapshot(self._engine) as connection:
            synthetic = connection.execute(
                text(_SYNTHETIC), {"provider": REPLAY_PROVIDER}
            ).scalar_one()
            provider = provider_of(synthetic)
            row = connection.execute(text(_WORKER)).mappings().first()
            worker = None if row is None else WorkerRow(**row)
            asked = window(synthetic, worker)
            quota = connection.execute(
                text(_QUOTA),
                {
                    "provider": provider,
                    "account": LEDGER_ACCOUNT,
                    "purpose": Purpose.LIVE.value,
                    "since": asked.now - DAILY_WINDOW,
                    "now": asked.now,
                },
            ).one()
            last_poll = connection.execute(
                text(_LAST_POLL), {"provider": provider, "endpoint": LIVE_ENDPOINT}
            ).scalar()
            return LiveSnapshot(
                synthetic,
                worker,
                QuotaRow(*quota),
                connection.execute(text(_HEAD)).scalar_one(),
                last_poll,
                _matches(connection, provider, asked),
            )

    def history(self, fixture_id: int, after: int, limit: int) -> LiveHistory:
        params = {"id": fixture_id, "after": after, "limit": limit}
        with snapshot(self._engine) as connection:
            scope = read_scope(connection, "f.fixture_id = :id", {"id": fixture_id})
            if not scope.matches:
                raise ResourceNotFound
            synthetic = connection.execute(
                text(_SYNTHETIC_FIXTURE),
                {"provider": REPLAY_PROVIDER, "id": fixture_id},
            ).scalar_one()
            found = connection.execute(text(_HISTORY), params).mappings()
            states = [_state(row, "observed_at") for row in found]
            seen = connection.execute(text(_SEEN), params).scalar()
        return LiveHistory(synthetic, seen, states, scope)

    def changes_after(self, after: int) -> tuple[int, Sequence[Change]]:
        with snapshot(self._engine) as connection:
            head = connection.execute(text(_HEAD)).scalar_one()
            # One snapshot: nothing here is newer than the head just read.
            params = {"after": max(after, head - BACKLOG)}
            found = connection.execute(text(_CHANGES), params).all()
        return head, [Change(*row) for row in found]
