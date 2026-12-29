"""Injuries and match detail as complete, append-only snapshots."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text

from src.adapters.db.silver_common import (
    PayloadStore,
    execute_many,
    insert,
)
from src.application.ports import (
    RejectedRow,
    RowParserPort,
    SnapshotBatch,
    StoredPayload,
)
from src.domain.fixtures import normalise_name
from src.domain.match_detail import (
    EventRow,
    InjuryRow,
    MatchRow,
    PlayerRef,
    SnapshotKind,
)
from src.domain.players import is_abbreviated


@dataclass(frozen=True)
class _Table:
    name: str
    columns: tuple[str, ...]  # besides snapshot_id, row_no, fixture_id, team_id


_TABLES = {
    SnapshotKind.INJURIES: _Table(
        "silver.injury_observations", ("player_id", "report_kind", "reason")
    ),
    SnapshotKind.EVENTS: _Table(
        "silver.fixture_events",
        (
            "player_id",
            "related_player_id",
            "related_role",
            "event_type",
            "detail",
            "comments",
            "elapsed",
            "extra",
        ),
    ),
    SnapshotKind.LINEUPS: _Table(
        "silver.fixture_lineups",
        (
            "player_id",
            "is_starter",
            "position",
            "shirt_number",
            "grid",
            "formation",
        ),
    ),
    SnapshotKind.STATISTICS: _Table(
        "silver.fixture_statistics", ("stat_code", "value", "unit")
    ),
    SnapshotKind.PLAYERS: _Table(
        "silver.player_statistics", ("player_id", "stat_code", "value", "unit")
    ),
}


# A picture of one team only must not replace a complete one.
_BOTH_TEAMS = {SnapshotKind.STATISTICS, SnapshotKind.LINEUPS, SnapshotKind.PLAYERS}


@dataclass(frozen=True)
class _Fixture:
    fixture_id: int
    season_id: int
    teams: dict[str, int]  # external id to team_id
    kickoff_at: datetime


def _players(row: MatchRow) -> list[PlayerRef]:
    people = [getattr(row, "player", None), getattr(row, "related", None)]
    return [person for person in people if person]


class PostgresSnapshotStore(PayloadStore):
    def _write(
        self,
        connection: Connection,
        provider: str,
        parser: RowParserPort,
        payload: StoredPayload,
        batch: SnapshotBatch,
    ) -> tuple[int, int, int, Sequence[RejectedRow]]:
        rejected = list(batch.rejected)
        if any(r.row_index is None for r in rejected):
            return 0, 0, 0, rejected
        if batch.kind is SnapshotKind.INJURIES:
            season_id = self._season_id(connection, provider, payload)
            rows, fixtures = self._injury_rows(
                connection, provider, season_id, batch, rejected
            )
            fixture_id = None
        else:
            external = str(payload.params.get("fixture"))
            fixtures = self._fixtures(connection, provider, [external])
            fixture = fixtures.get(external)
            teams = {r.team_external_id for r in batch.rows}
            problem = None
            if fixture is None:
                problem = "DQ01", "unknown fixture"
            elif not teams <= fixture.teams.keys():
                # The id comes from the file name, so the whole file is suspect.
                problem = "DQ01", "a team is not in the fixture"
            elif batch.kind in _BOTH_TEAMS and teams != fixture.teams.keys():
                problem = "DQ03", "a team has no usable rows"
            if problem:
                rejected.append(RejectedRow(None, *problem))
                return 0, 0, 0, rejected
            assert fixture is not None  # otherwise there is a problem
            rows = list(batch.rows)
            fixture_id, season_id = fixture.fixture_id, fixture.season_id
        # An all-rejected payload must not hide an earlier good snapshot.
        if season_id is None or (batch.row_count and not rows):
            return 0, 0, 0, rejected

        def fixture_of(row: MatchRow) -> _Fixture:
            key = (
                row.fixture_external_id
                if isinstance(row, InjuryRow)
                else str(payload.params["fixture"])
            )
            return fixtures[key]

        player_ids, created, reviews = self._publish_players(
            connection, provider, payload, rows, fixture_of
        )
        records = [self._record(row, fixture_of(row), player_ids) for row in rows]
        added = self._publish_snapshot(
            connection,
            provider,
            parser.version,
            payload,
            batch.kind,
            None if fixture_id else season_id,
            fixture_id,
            records,
        )
        self._publish_coverage(connection, provider, season_id, batch.kind)
        return created, added, reviews, rejected

    def _season_id(
        self, connection: Connection, provider: str, payload: StoredPayload
    ) -> int | None:
        return connection.execute(
            text(
                "SELECT s.season_id FROM silver.seasons s "
                "JOIN silver.league_external_ids l USING (league_id) "
                "WHERE l.provider = :provider AND l.external_id = :league "
                "AND s.label = :label"
            ),
            {
                "provider": provider,
                "league": str(payload.params.get("league")),
                "label": str(payload.params.get("season")),
            },
        ).scalar()

    def _fixtures(
        self, connection: Connection, provider: str, externals: list[str]
    ) -> dict[str, _Fixture]:
        found = connection.execute(
            text(
                "SELECT fx.external_id, f.fixture_id, f.season_id, "
                "h.external_id, f.home_team_id, a.external_id, f.away_team_id, "
                "r.kickoff_at FROM silver.fixture_external_ids fx "
                "JOIN silver.fixtures f USING (fixture_id) "
                "JOIN silver.team_external_ids h "
                "ON h.team_id = f.home_team_id AND h.provider = fx.provider "
                "JOIN silver.team_external_ids a "
                "ON a.team_id = f.away_team_id AND a.provider = fx.provider "
                "JOIN silver.current_fixture_revisions r "
                "ON r.fixture_id = f.fixture_id "
                "WHERE fx.provider = :provider AND fx.external_id = ANY(:externals)"
            ),
            {"provider": provider, "externals": externals},
        )
        return {
            external: _Fixture(
                fixture_id, season, {home: home_id, away: away_id}, kickoff
            )
            for (
                external,
                fixture_id,
                season,
                home,
                home_id,
                away,
                away_id,
                kickoff,
            ) in found
        }

    def _injury_rows(
        self,
        connection: Connection,
        provider: str,
        season_id: int | None,
        batch: SnapshotBatch,
        rejected: list[RejectedRow],
    ) -> tuple[list[MatchRow], dict[str, _Fixture]]:
        injuries = [r for r in batch.rows if isinstance(r, InjuryRow)]
        fixtures = self._fixtures(
            connection, provider, list({r.fixture_external_id for r in injuries})
        )
        kept: list[MatchRow] = []
        for row in injuries:
            fixture = fixtures.get(row.fixture_external_id)
            if fixture is None or fixture.season_id != season_id:
                problem = "unknown fixture for this season"
            elif row.team_external_id not in fixture.teams:
                problem = "team is not in the fixture"
            else:
                kept.append(row)
                continue
            rejected.append(RejectedRow(row.row_no, "DQ01", problem))
        return kept, fixtures

    def _publish_players(
        self,
        connection: Connection,
        provider: str,
        payload: StoredPayload,
        rows: Sequence[MatchRow],
        fixture_of: Any,
    ) -> tuple[dict[str, int], int, int]:
        sightings: dict[tuple[str, str], datetime] = {}
        for row in rows:
            kickoff = fixture_of(row).kickoff_at
            for player in _players(row):
                key = (player.external_id, player.name)
                sightings[key] = max(sightings.get(key, kickoff), kickoff)
        if not sightings:
            return {}, 0, 0
        ids, created = self._publish_names(
            connection, "player", provider, payload.observed_at, sightings
        )
        full_names = {
            normalise_name(name) for _, name in sightings if not is_abbreviated(name)
        }
        reviews = self._open_reviews(
            connection, "player", ids.values(), payload.payload_id, list(full_names)
        )
        return ids, created, reviews

    def _record(
        self, row: MatchRow, fixture: _Fixture, player_ids: dict[str, int]
    ) -> dict[str, Any]:
        record = {
            "fixture_id": fixture.fixture_id,
            "team_id": fixture.teams[row.team_external_id],
            **{
                name: value
                for name, value in vars(row).items()
                if name
                not in (
                    "row_no",
                    "team_external_id",
                    "fixture_external_id",
                    "player",
                    "related",
                )
            },
        }
        player = getattr(row, "player", None)
        if hasattr(row, "player"):
            record["player_id"] = player_ids[player.external_id] if player else None
        if isinstance(row, EventRow):
            related = row.related
            record["related_player_id"] = (
                player_ids[related.external_id] if related else None
            )
        record["row_no"] = row.row_no
        return record

    def _publish_snapshot(
        self,
        connection: Connection,
        provider: str,
        parser_version: str,
        payload: StoredPayload,
        kind: SnapshotKind,
        season_id: int | None,
        fixture_id: int | None,
        records: list[dict[str, Any]],
    ) -> int:
        """Store the picture, and its rows only if this content is new.

        Every payload gets its own snapshot, so the latest observation is current
        even when it repeats older content, which a late payload cannot undo.
        """
        content = [
            json.dumps(
                {k: v for k, v in record.items() if k != "row_no"},
                sort_keys=True,
                default=str,
                ensure_ascii=False,
            )
            for record in records
        ]
        # The order of events is information; elsewhere it is not.
        if kind is not SnapshotKind.EVENTS:
            content.sort()
        digest = hashlib.sha256("\n".join(content).encode()).hexdigest()
        scope = {
            "provider": provider,
            "kind": kind.value,
            "season_id": season_id,
            "fixture_id": fixture_id,
            "digest": digest,
        }
        same = connection.execute(
            text(
                "SELECT content_snapshot_id FROM silver.snapshots "
                "WHERE provider = :provider AND kind = :kind "
                "AND season_id IS NOT DISTINCT FROM :season_id "
                "AND fixture_id IS NOT DISTINCT FROM :fixture_id "
                "AND content_sha256 = :digest LIMIT 1"
            ),
            scope,
        ).scalar()
        snapshot_id = connection.execute(
            text("SELECT nextval('silver.snapshots_snapshot_id_seq')")
        ).scalar_one()
        connection.execute(
            insert(
                "silver.snapshots",
                (
                    "snapshot_id",
                    "provider",
                    "kind",
                    "season_id",
                    "fixture_id",
                    "payload_id",
                    "parser_version",
                    "observed_at",
                    "available_at",
                    "content_sha256",
                    "content_snapshot_id",
                ),
            ),
            {
                **{k: v for k, v in scope.items() if k != "digest"},
                "snapshot_id": snapshot_id,
                "payload_id": payload.payload_id,
                "parser_version": parser_version,
                "observed_at": payload.observed_at,
                "available_at": payload.observed_at,
                "content_sha256": digest,
                "content_snapshot_id": same or snapshot_id,
            },
        )
        if same:
            return 0
        table = _TABLES[kind]
        columns = (
            "snapshot_id",
            "row_no",
            "fixture_id",
            "team_id",
            *table.columns,
        )
        self._insert_rows(
            connection,
            table.name,
            columns,
            [{**record, "snapshot_id": snapshot_id} for record in records],
        )
        return len(records)

    def _insert_rows(
        self,
        connection: Connection,
        table: str,
        columns: tuple[str, ...],
        records: list[dict[str, Any]],
    ) -> None:
        execute_many(connection, insert(table, columns), records)

    def _publish_coverage(
        self,
        connection: Connection,
        provider: str,
        season_id: int,
        kind: SnapshotKind,
    ) -> None:
        """Fixtures with data in the current snapshots, over the whole season."""
        if kind is SnapshotKind.INJURIES:
            covered = (
                "SELECT count(DISTINCT r.fixture_id) "
                "FROM silver.current_injury_observations r "
                "JOIN silver.fixtures f USING (fixture_id) "
                "WHERE r.provider = :provider AND f.season_id = :season_id"
            )
        else:
            covered = (
                "SELECT count(*) FROM silver.current_snapshots c "
                "JOIN silver.fixtures f USING (fixture_id) "
                "WHERE c.provider = :provider AND c.kind = :kind "
                "AND f.season_id = :season_id"
            )
        connection.execute(
            text(
                "INSERT INTO metadata.coverage (provider, season_id, capability, "
                "observed_at, fixtures_covered, fixtures_total) "
                "SELECT :provider, :season_id, :kind, max(s.observed_at), "
                f"({covered}), "
                "(SELECT count(*) FROM silver.fixtures "
                "WHERE season_id = :season_id) "
                "FROM silver.snapshots s LEFT JOIN silver.fixtures f "
                "USING (fixture_id) WHERE s.provider = :provider AND s.kind = :kind "
                "AND coalesce(s.season_id, f.season_id) = :season_id "
                "ON CONFLICT (provider, season_id, capability, observed_at) "
                "DO UPDATE SET fixtures_covered = excluded.fixtures_covered, "
                "fixtures_total = excluded.fixtures_total"
            ),
            {"provider": provider, "season_id": season_id, "kind": kind.value},
        )
