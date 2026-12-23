"""Canonical fixtures in PostgreSQL. One transaction and one lock per payload."""

import hashlib
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from src.application.ports import (
    FixtureBatch,
    FixtureParserPort,
    PublishResult,
    RejectedRow,
    StoredPayload,
)
from src.domain.fixtures import NormalisedFixture, normalise_name

_LOCK_KEY = int.from_bytes(
    hashlib.sha256(b"silver\0fixtures").digest()[:8], "big", signed=True
)
# What makes two observations of a fixture different.
_CONTENT = (
    "kickoff_at",
    "status",
    "round",
    "stage",
    "venue_id",
    "ft_home",
    "ft_away",
    "et_home",
    "et_away",
    "pen_home",
    "pen_away",
)
_REVISION = (
    "fixture_id",
    "revision_no",
    *_CONTENT,
    "observed_at",
    "available_at",
    "payload_id",
)


def _insert(table: str, columns: Sequence[str], suffix: str = "") -> Any:
    names = ", ".join(columns)
    values = ", ".join(f":{column}" for column in columns)
    return text(f"INSERT INTO {table} ({names}) VALUES ({values}) {suffix}")


def _execute_many(connection: Connection, statement: Any, rows: list[dict]) -> None:
    if rows:
        connection.execute(statement, rows)


def _known_ids(
    connection: Connection, entity: str, provider: str, externals: Sequence[str]
) -> dict[str, int]:
    found = connection.execute(
        text(
            f"SELECT external_id, {entity}_id FROM silver.{entity}_external_ids "
            "WHERE provider = :provider AND external_id = ANY(:externals)"
        ),
        {"provider": provider, "externals": list(externals)},
    )
    return {external: entity_id for external, entity_id in found}


def _create_entities(
    connection: Connection, entity: str, provider: str, rows: dict[str, dict]
) -> dict[str, int]:
    """A new provider id is always a new entity. Ids are reserved up front."""
    if not rows:
        return {}
    ids = connection.execute(
        text(
            "SELECT nextval(pg_get_serial_sequence(:table, :column)) "
            "FROM generate_series(1, :count)"
        ),
        {
            "table": f"silver.{entity}s",
            "column": f"{entity}_id",
            "count": len(rows),
        },
    ).scalars()
    created = dict(zip(rows, ids, strict=True))
    columns = (f"{entity}_id", *next(iter(rows.values())))
    connection.execute(
        _insert(f"silver.{entity}s", columns),
        [{f"{entity}_id": created[key], **row} for key, row in rows.items()],
    )
    connection.execute(
        _insert(
            f"silver.{entity}_external_ids",
            ("provider", "external_id", f"{entity}_id"),
        ),
        [
            {"provider": provider, "external_id": key, f"{entity}_id": entity_id}
            for key, entity_id in created.items()
        ],
    )
    return created


def _resolve_named(
    connection: Connection,
    entity: str,
    provider: str,
    seen: dict[str, dict],
) -> dict[str, int]:
    """Leagues and venues: the name of the latest match is the current one."""
    ids = _known_ids(connection, entity, provider, list(seen))
    changes = ", ".join(
        f"{column} = :{column}"
        for column in (
            "name",
            "normalized_name",
            "name_kickoff_at",
            "name_observed_at",
        )
    )
    _execute_many(
        connection,
        text(
            f"UPDATE silver.{entity}s SET {changes} WHERE {entity}_id = :id AND "
            "(name_kickoff_at, name_observed_at) < "
            "(:name_kickoff_at, :name_observed_at)"
        ),
        [{"id": ids[key], **row} for key, row in seen.items() if key in ids],
    )
    new = {key: row for key, row in seen.items() if key not in ids}
    return ids | _create_entities(connection, entity, provider, new)


def _named(
    values: dict[str, dict], key: str, name: str, extra: dict, when: tuple
) -> None:
    """Keep, per external id, the name seen with the latest kickoff."""
    if key not in values or values[key]["name_kickoff_at"] < when[0]:
        values[key] = {
            "name": name,
            "normalized_name": normalise_name(name),
            **extra,
            "name_kickoff_at": when[0],
            "name_observed_at": when[1],
        }


def _restored(
    revisions: list, later: Any, position: tuple[Any, UUID]
) -> dict[str, Any] | None:
    """A late revision must not leak into a later observation.

    If that observation added no revision because it repeated an older one, its
    content needs a revision of its own, at its own time.
    """
    if later is None:
        return None
    seen = next(r for r in revisions if r["revision_no"] == later["revision_no"])
    if (seen["observed_at"], seen["payload_id"]) >= position:
        return None
    return {
        "fixture_id": later["fixture_id"],
        **{column: seen[column] for column in _CONTENT},
        "observed_at": later["observed_at"],
        "available_at": later["observed_at"],
        "payload_id": later["payload_id"],
    }


class PostgresSilverStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def pending_payload_ids(
        self, provider: str, endpoint: str, parser_version: str
    ) -> list[UUID]:
        with self._engine.connect() as connection:
            return list(
                connection.execute(
                    text(
                        "SELECT payload_id FROM bronze.raw_payloads p "
                        "WHERE provider = :provider AND endpoint = :endpoint "
                        "AND NOT EXISTS (SELECT 1 FROM metadata.payload_transforms t "
                        "WHERE t.payload_id = p.payload_id "
                        "AND t.parser_version = :version) "
                        "ORDER BY observed_at, payload_id"
                    ),
                    {
                        "provider": provider,
                        "endpoint": endpoint,
                        "version": parser_version,
                    },
                ).scalars()
            )

    def load_payload(self, payload_id: UUID) -> StoredPayload:
        with self._engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT payload_id, observed_at, canonical_params, results, "
                    "payload FROM bronze.raw_payloads WHERE payload_id = :id"
                ),
                {"id": payload_id},
            ).one()
        return StoredPayload(*row)

    def publish(
        self,
        run_id: UUID,
        provider: str,
        parser: FixtureParserPort,
        payload: StoredPayload,
        batch: FixtureBatch,
    ) -> PublishResult | None:
        # The checkpoint must be read after waiting for the lock, which needs
        # READ COMMITTED (as in the quota ledger).
        with (
            self._engine.connect().execution_options(
                isolation_level="READ COMMITTED"
            ) as connection,
            connection.begin(),
        ):
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY}
            )
            done = connection.execute(
                text(
                    "SELECT 1 FROM metadata.payload_transforms "
                    "WHERE payload_id = :id AND parser_version = :version"
                ),
                {"id": payload.payload_id, "version": parser.version},
            ).first()
            if done:
                return None
            fixtures, conflicts = self._split_conflicts(
                connection, provider, batch.fixtures
            )
            rejected = (
                *batch.rejected,
                *(
                    RejectedRow(
                        batch.row_indexes[key],
                        "DQ01",
                        "fixture changed teams or season",
                    )
                    for key in conflicts
                ),
            )
            created, revisions, reviews = self._publish_fixtures(
                connection, provider, payload, fixtures
            )
            self._quarantine(connection, parser.version, payload, rejected)
            self._record_quality(connection, run_id, parser, batch, rejected)
            self._checkpoint(connection, run_id, parser.version, payload)
        return PublishResult(created, revisions, len(rejected), reviews)

    def _split_conflicts(
        self,
        connection: Connection,
        provider: str,
        fixtures: Sequence[NormalisedFixture],
    ) -> tuple[list[NormalisedFixture], list[str]]:
        """A fixture id must keep its teams, league and season."""
        stored = connection.execute(
            text(
                "SELECT fx.external_id, l.external_id, s.label, h.external_id, "
                "a.external_id FROM silver.fixture_external_ids fx "
                "JOIN silver.fixtures f USING (fixture_id) "
                "JOIN silver.seasons s USING (season_id) "
                "JOIN silver.league_external_ids l "
                "ON l.league_id = s.league_id AND l.provider = fx.provider "
                "JOIN silver.team_external_ids h "
                "ON h.team_id = f.home_team_id AND h.provider = fx.provider "
                "JOIN silver.team_external_ids a "
                "ON a.team_id = f.away_team_id AND a.provider = fx.provider "
                "WHERE fx.provider = :provider AND fx.external_id = ANY(:externals)"
            ),
            {"provider": provider, "externals": [f.external_id for f in fixtures]},
        )
        identity = {row[0]: tuple(row[1:]) for row in stored}
        kept: list[NormalisedFixture] = []
        conflicts: list[str] = []
        for f in fixtures:
            current = (
                f.league.external_id,
                f.season_label,
                f.home.external_id,
                f.away.external_id,
            )
            if identity.get(f.external_id, current) == current:
                kept.append(f)
            else:
                conflicts.append(f.external_id)
        return kept, conflicts

    def _publish_fixtures(
        self,
        connection: Connection,
        provider: str,
        payload: StoredPayload,
        fixtures: Sequence[NormalisedFixture],
    ) -> tuple[int, int, int]:
        """Returns fixtures created, revisions added and mapping reviews opened."""
        if not fixtures:
            return 0, 0, 0
        observed_at = payload.observed_at
        leagues: dict[str, dict] = {}
        venues: dict[str, dict] = {}
        for f in fixtures:
            when = (f.kickoff_at, observed_at)
            _named(
                leagues,
                f.league.external_id,
                f.league.name,
                {"country": f.league.country},
                when,
            )
            if f.venue:
                _named(
                    venues,
                    f.venue.external_id,
                    f.venue.name,
                    {"city": f.venue.city},
                    when,
                )
        league_ids = _resolve_named(connection, "league", provider, leagues)
        venue_ids = _resolve_named(connection, "venue", provider, venues)
        team_ids = self._publish_teams(connection, provider, observed_at, fixtures)
        season_ids = self._publish_seasons(connection, league_ids, fixtures)

        externals = [f.external_id for f in fixtures]
        fixture_ids = _known_ids(connection, "fixture", provider, externals)
        new = {
            f.external_id: {
                "season_id": season_ids[
                    league_ids[f.league.external_id], f.season_label
                ],
                "home_team_id": team_ids[f.home.external_id],
                "away_team_id": team_ids[f.away.external_id],
            }
            for f in fixtures
            if f.external_id not in fixture_ids
        }
        fixture_ids |= _create_entities(connection, "fixture", provider, new)
        revisions = self._publish_revisions(
            connection, payload, fixtures, fixture_ids, venue_ids
        )
        reviews = sum(
            self._open_reviews(connection, entity, ids.values(), payload.payload_id)
            for entity, ids in (
                ("league", league_ids),
                ("team", team_ids),
                ("venue", venue_ids),
            )
        )
        return len(new), revisions, reviews

    def _publish_teams(
        self,
        connection: Connection,
        provider: str,
        observed_at: Any,
        fixtures: Sequence[NormalisedFixture],
    ) -> dict[str, int]:
        names: dict[tuple[str, str], Any] = {}
        first: dict[str, str] = {}
        for f in fixtures:
            for team in (f.home, f.away):
                key = (team.external_id, team.name)
                names[key] = max(names.get(key, f.kickoff_at), f.kickoff_at)
                first.setdefault(team.external_id, team.name)
        ids = _known_ids(connection, "team", provider, list(first))
        new = {key: {"name": name} for key, name in first.items() if key not in ids}
        ids |= _create_entities(connection, "team", provider, new)
        connection.execute(
            _insert(
                "silver.team_names",
                (
                    "team_id",
                    "name",
                    "normalized_name",
                    "latest_kickoff_at",
                    "latest_observed_at",
                ),
                "ON CONFLICT (team_id, name) DO UPDATE SET latest_kickoff_at = "
                "greatest(team_names.latest_kickoff_at, excluded.latest_kickoff_at), "
                "latest_observed_at = greatest(team_names.latest_observed_at, "
                "excluded.latest_observed_at)",
            ),
            [
                {
                    "team_id": ids[external],
                    "name": name,
                    "normalized_name": normalise_name(name),
                    "latest_kickoff_at": kickoff,
                    "latest_observed_at": observed_at,
                }
                for (external, name), kickoff in names.items()
            ],
        )
        connection.execute(
            text(
                "UPDATE silver.teams t SET name = n.name FROM ("
                "SELECT DISTINCT ON (team_id) team_id, name FROM silver.team_names "
                "WHERE team_id = ANY(:ids) ORDER BY team_id, latest_kickoff_at DESC, "
                "latest_observed_at DESC, name) n "
                "WHERE t.team_id = n.team_id AND t.name <> n.name"
            ),
            {"ids": list(ids.values())},
        )
        return ids

    def _publish_seasons(
        self,
        connection: Connection,
        league_ids: dict[str, int],
        fixtures: Sequence[NormalisedFixture],
    ) -> dict[tuple[int, str], int]:
        wanted = {(league_ids[f.league.external_id], f.season_label) for f in fixtures}
        connection.execute(
            _insert(
                "silver.seasons",
                ("league_id", "label"),
                "ON CONFLICT (league_id, label) DO NOTHING",
            ),
            [{"league_id": league, "label": label} for league, label in wanted],
        )
        found = connection.execute(
            text(
                "SELECT league_id, label, season_id FROM silver.seasons "
                "WHERE league_id = ANY(:leagues)"
            ),
            {"leagues": list(league_ids.values())},
        )
        return {(league, label): season for league, label, season in found}

    def _publish_revisions(
        self,
        connection: Connection,
        payload: StoredPayload,
        fixtures: Sequence[NormalisedFixture],
        fixture_ids: dict[str, int],
        venue_ids: dict[str, int],
    ) -> int:
        """Append a revision when the content differs from the one before it.

        "Before" means by (observed_at, payload_id), not by insertion, and the
        current revision is the greatest of (observed_at, payload_id,
        revision_no). So an older payload processed late is kept as history and
        never becomes current.
        """
        ids = [fixture_ids[f.external_id] for f in fixtures]
        history: dict[int, list] = {}
        for row in connection.execute(
            text(
                "SELECT * FROM silver.fixture_revisions "
                "WHERE fixture_id = ANY(:ids) "
                "ORDER BY fixture_id, observed_at, payload_id, revision_no"
            ),
            {"ids": ids},
        ).mappings():
            history.setdefault(row["fixture_id"], []).append(row)
        later = self._next_observations(connection, ids, payload)
        observed_at = payload.observed_at
        position = (observed_at, payload.payload_id)
        added: list[dict] = []
        observations: list[dict] = []
        for f in fixtures:
            fixture_id = fixture_ids[f.external_id]
            content = {
                "kickoff_at": f.kickoff_at,
                "status": f.status,
                "round": f.round,
                "stage": f.stage.value,
                "venue_id": venue_ids[f.venue.external_id] if f.venue else None,
                "ft_home": f.regulation.home,
                "ft_away": f.regulation.away,
                "et_home": f.extra_time.home,
                "et_away": f.extra_time.away,
                "pen_home": f.penalties.home,
                "pen_away": f.penalties.away,
            }
            revisions = history.get(fixture_id, [])
            previous = next(
                (
                    r
                    for r in reversed(revisions)
                    if (r["observed_at"], r["payload_id"]) <= position
                ),
                None,
            )
            seen = {"fixture_id": fixture_id, "payload_id": payload.payload_id}
            if previous and all(previous[c] == content[c] for c in _CONTENT):
                revision_no = previous["revision_no"]
            else:
                revision_no = 1 + max((r["revision_no"] for r in revisions), default=0)
                added.append(
                    {
                        **seen,
                        "revision_no": revision_no,
                        **content,
                        "observed_at": observed_at,
                        # When a historic result was first known is decided in S04.
                        "available_at": observed_at,
                    }
                )
                restored = _restored(revisions, later.get(fixture_id), position)
                if restored and any(restored[c] != content[c] for c in _CONTENT):
                    added.append({**restored, "revision_no": revision_no + 1})
            observations.append(
                {**seen, "observed_at": observed_at, "revision_no": revision_no}
            )
        _execute_many(connection, _insert("silver.fixture_revisions", _REVISION), added)
        _execute_many(
            connection,
            _insert(
                "silver.fixture_observations",
                ("fixture_id", "payload_id", "observed_at", "revision_no"),
                "ON CONFLICT (fixture_id, payload_id) "
                "DO UPDATE SET revision_no = excluded.revision_no",
            ),
            observations,
        )
        # A restored revision now is what its later observation saw.
        _execute_many(
            connection,
            text(
                "UPDATE silver.fixture_observations SET revision_no = :revision_no "
                "WHERE fixture_id = :fixture_id AND payload_id = :payload_id"
            ),
            [r for r in added if r["payload_id"] != payload.payload_id],
        )
        return len(added)

    def _next_observations(
        self, connection: Connection, ids: list[int], payload: StoredPayload
    ) -> dict[int, Any]:
        """Per fixture, the first observation made after this payload."""
        found = connection.execute(
            text(
                "SELECT DISTINCT ON (fixture_id) * FROM silver.fixture_observations "
                "WHERE fixture_id = ANY(:ids) "
                "AND (observed_at, payload_id) > (:observed_at, :payload_id) "
                "ORDER BY fixture_id, observed_at, payload_id"
            ),
            {
                "ids": ids,
                "observed_at": payload.observed_at,
                "payload_id": payload.payload_id,
            },
        ).mappings()
        return {row["fixture_id"]: row for row in found}

    def _open_reviews(
        self,
        connection: Connection,
        entity: str,
        ids: Any,
        payload_id: UUID,
    ) -> int:
        """Record same-name pairs once. Nothing is ever merged here."""
        table = "team_names" if entity == "team" else f"{entity}s"
        opened = connection.execute(
            text(
                "INSERT INTO metadata.mapping_reviews (entity_type, first_id, "
                "second_id, normalized_name, payload_id, created_at) "
                f"SELECT :entity, a.{entity}_id, b.{entity}_id, a.normalized_name, "
                f":payload_id, now() FROM silver.{table} a "
                f"JOIN silver.{table} b ON a.normalized_name = b.normalized_name "
                f"AND a.{entity}_id < b.{entity}_id "
                f"WHERE a.{entity}_id = ANY(:ids) OR b.{entity}_id = ANY(:ids) "
                "ON CONFLICT (entity_type, first_id, second_id) DO NOTHING "
                "RETURNING review_id"
            ),
            {"entity": entity, "ids": list(ids), "payload_id": payload_id},
        )
        return len(opened.all())

    def _quarantine(
        self,
        connection: Connection,
        parser_version: str,
        payload: StoredPayload,
        rejected: Sequence[RejectedRow],
    ) -> None:
        _execute_many(
            connection,
            text(
                "INSERT INTO bronze.quarantine (payload_id, row_index, rule_id, "
                "reason, parser_version, created_at) VALUES (:payload_id, "
                ":row_index, :rule_id, :reason, :parser_version, now())"
            ),
            [
                {
                    "payload_id": payload.payload_id,
                    "row_index": r.row_index,
                    "rule_id": r.rule_id,
                    "reason": r.reason,
                    "parser_version": parser_version,
                }
                for r in rejected
            ],
        )

    def _record_quality(
        self,
        connection: Connection,
        run_id: UUID,
        parser: FixtureParserPort,
        batch: FixtureBatch,
        rejected: Sequence[RejectedRow],
    ) -> None:
        """One row per rule and run, accumulated payload by payload."""
        failures = [r.rule_id for r in rejected]
        failures += [w.rule_id for w in batch.warnings]
        connection.execute(
            text(
                "INSERT INTO metadata.data_quality_results AS q (run_id, rule_id, "
                "severity, checked, failed, passed) VALUES (:run_id, :rule_id, "
                ":severity, :checked, :failed, :failed = 0) "
                "ON CONFLICT (run_id, rule_id) DO UPDATE SET "
                "checked = q.checked + excluded.checked, "
                "failed = q.failed + excluded.failed, "
                "passed = q.passed AND excluded.passed"
            ),
            [
                {
                    "run_id": run_id,
                    "rule_id": rule_id,
                    "severity": severity,
                    "checked": batch.row_count,
                    "failed": failures.count(rule_id),
                }
                for rule_id, severity in parser.rules
            ],
        )

    def _checkpoint(
        self,
        connection: Connection,
        run_id: UUID,
        parser_version: str,
        payload: StoredPayload,
    ) -> None:
        connection.execute(
            text(
                "INSERT INTO metadata.payload_transforms (payload_id, "
                "parser_version, run_id, processed_at) "
                "VALUES (:payload_id, :version, :run_id, now())"
            ),
            {
                "payload_id": payload.payload_id,
                "version": parser_version,
                "run_id": run_id,
            },
        )
