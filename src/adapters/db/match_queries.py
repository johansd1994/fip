"""Stored match detail and player statistics from silver."""

from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import datetime

from sqlalchemy import Connection, Engine, RowMapping, text

from src.adapters.db.player_teams import chosen, seen_with
from src.adapters.db.query_scope import FIXTURE_ROWS, read_scope
from src.adapters.db.read_engine import snapshot
from src.application.queries.fixtures import Ref
from src.application.queries.match_detail import (
    Event,
    FixtureCollected,
    Injury,
    Snapshot,
    Statistic,
)
from src.application.queries.players import PlayerStat, PlayerStats
from src.application.queries.teams import MetricFilters
from src.domain.match_detail import SnapshotKind

# The revision current among those stored by then, as in the fixture detail.
_FIXTURE = """
SELECT f.season_id, r.status, r.kickoff_at
FROM silver.fixtures f
LEFT JOIN LATERAL (
    SELECT x.status, x.kickoff_at FROM silver.fixture_revisions x
    WHERE x.fixture_id = f.fixture_id
        AND (CAST(:as_of AS timestamptz) IS NULL OR x.available_at <= :as_of)
    ORDER BY x.observed_at DESC, x.payload_id DESC, x.revision_no DESC
    LIMIT 1
) r ON true
WHERE f.fixture_id = :fixture
"""

# Injuries are collected per season, the rest per fixture. The order is that of
# the silver.current_snapshots view.
_SNAPSHOT = """
SELECT content_snapshot_id, observed_at, provider FROM silver.snapshots
WHERE kind = :kind AND (fixture_id = :fixture OR season_id = :season)
    AND (CAST(:as_of AS timestamptz) IS NULL OR available_at <= :as_of)
ORDER BY observed_at DESC, payload_id DESC, snapshot_id DESC
LIMIT 1
"""


def _rows(table: str, columns: str, joins: str, order: str, where: str = "") -> str:
    return f"""
    SELECT t.team_id, t.name AS team, {columns}
    FROM silver.{table} o
    JOIN silver.fixtures f ON f.fixture_id = o.fixture_id
    JOIN silver.teams t ON t.team_id = o.team_id
    {joins}
    WHERE o.snapshot_id = :snapshot AND o.fixture_id = :fixture {where}
    ORDER BY {order}
    LIMIT :limit
    """


_PLAYER = "JOIN silver.players p ON p.player_id = o.player_id"
_HOME_FIRST = "o.team_id <> f.home_team_id"


def _ref(row: RowMapping, name: str) -> Ref | None:
    found = row[f"{name}_id"]
    return None if found is None else Ref(found, row[name])


def _team(row: RowMapping) -> Ref:
    return Ref(row["team_id"], row["team"])


_QUERIES: dict[SnapshotKind, tuple[str, Callable]] = {
    SnapshotKind.INJURIES: (
        _rows(
            "injury_observations",
            "p.player_id, p.name AS player, o.report_kind, o.reason",
            _PLAYER,
            f"{_HOME_FIRST}, p.name, o.row_no",
        ),
        lambda row: Injury(
            _team(row),
            Ref(row["player_id"], row["player"]),
            row["report_kind"],
            row["reason"],
        ),
    ),
    SnapshotKind.EVENTS: (
        _rows(
            "fixture_events",
            "o.row_no, o.player_id, p.name AS player, "
            "o.related_player_id AS related_id, q.name AS related, "
            "o.related_role, o.event_type, o.detail, o.elapsed, o.extra",
            "LEFT JOIN silver.players p ON p.player_id = o.player_id "
            "LEFT JOIN silver.players q ON q.player_id = o.related_player_id",
            "o.row_no",
            "AND o.row_no > :after",
        ),
        lambda row: Event(
            row["row_no"],
            _team(row),
            _ref(row, "player"),
            _ref(row, "related"),
            row["related_role"],
            row["event_type"],
            row["detail"],
            row["elapsed"],
            row["extra"],
        ),
    ),
    SnapshotKind.STATISTICS: (
        _rows(
            "fixture_statistics",
            "o.stat_code, o.value, o.unit",
            "",
            f"{_HOME_FIRST}, o.stat_code",
        ),
        lambda row: Statistic(
            _team(row), row["stat_code"], _number(row["value"]), row["unit"]
        ),
    ),
}

_OF_MATCH = """
    (CAST(:season AS text) IS NULL OR s.label = :season)
    AND (CAST(:start AS timestamptz) IS NULL OR r.kickoff_at >= :start)
    AND (CAST(:end AS timestamptz) IS NULL OR r.kickoff_at <= :end)
"""

# The player's rows first: the preferred_player_statistics view reads every
# match before it gets to them.
_OF_PLAYER = f"""
WITH mine AS MATERIALIZED (
    SELECT fixture_id, snapshot_id, stat_code, value, unit
    FROM silver.player_statistics WHERE player_id = :player
), chosen AS MATERIALIZED ({chosen("SELECT fixture_id FROM mine")})
"""

_WITH_PLAYER = f"""
    {_OF_MATCH} AND f.fixture_id IN (
        {_OF_PLAYER}
        SELECT fixture_id FROM mine JOIN chosen USING (snapshot_id, fixture_id))
"""

_PLAYER_STATS = f"""{_OF_PLAYER}
SELECT o.fixture_id, o.stat_code, o.value, o.unit, c.provider
FROM {FIXTURE_ROWS}
JOIN mine o ON o.fixture_id = f.fixture_id
JOIN chosen c ON c.snapshot_id = o.snapshot_id AND c.fixture_id = o.fixture_id
WHERE {_OF_MATCH}
ORDER BY o.fixture_id, o.stat_code
"""

_COLLECTED = f"""
SELECT count(*) FROM {FIXTURE_ROWS}
WHERE EXISTS (
        SELECT 1 FROM silver.current_snapshots c
        WHERE c.fixture_id = f.fixture_id AND c.kind = 'players')
    AND {_OF_MATCH}
"""


def _number(value) -> float | None:
    return None if value is None else float(value)


def _collected(
    connection: Connection,
    kind: SnapshotKind,
    params: dict,
    after: int | None,
    limit: int | None,
) -> tuple[Snapshot | None, tuple]:
    found = connection.execute(text(_SNAPSHOT), params | {"kind": kind.value}).first()
    if found is None:
        return None, ()
    query, item = _QUERIES[kind]
    page = {
        "snapshot": found.content_snapshot_id,
        "after": -1 if after is None else after,
        "limit": limit,  # NULL: no limit
    }
    rows = connection.execute(text(query), params | page).mappings()
    stored = Snapshot(found.content_snapshot_id, found.observed_at, found.provider)
    return stored, tuple(item(row) for row in rows)


class PostgresMatchQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def fixture_rows(
        self,
        fixture_id: int,
        kind: SnapshotKind,
        as_of: datetime | None,
        after: int | None,
        limit: int | None,
    ) -> FixtureCollected | None:
        params = {"fixture": fixture_id, "as_of": as_of}
        with snapshot(self._engine) as connection:
            match = connection.execute(text(_FIXTURE), params).first()
            if match is None:
                return None
            # Events, statistics and the like must not match by season.
            season = match.season_id if kind is SnapshotKind.INJURIES else None
            stored, rows = _collected(
                connection, kind, params | {"season": season}, after, limit
            )
        return FixtureCollected(match.status, match.kickoff_at, stored, rows)

    def player_matches(
        self, player_id: int, filters: MetricFilters
    ) -> PlayerStats | None:
        params = asdict(filters) | {"player": player_id}
        with snapshot(self._engine) as connection:
            name = connection.execute(
                text("SELECT name FROM silver.players WHERE player_id = :player"),
                params,
            ).scalar()
            if name is None:
                return None
            rows = connection.execute(text(_PLAYER_STATS), params).all()
            collected = connection.execute(text(_COLLECTED), params).scalar_one()
            scope = read_scope(connection, _WITH_PLAYER, params)
            seen = seen_with(connection, [player_id]).get(player_id, ())
        # A match and its statistics may come from different providers.
        sources = {*scope.sources, *(row.provider for row in rows)}
        scope = replace(scope, sources=tuple(sorted(sources)))
        return PlayerStats(
            Ref(player_id, name),
            tuple(
                PlayerStat(row.fixture_id, row.stat_code, _number(row.value), row.unit)
                for row in rows
            ),
            collected,
            scope,
            seen,
        )
