"""What every silver writer shares: one transaction and one lock per payload,
the checkpoint, quarantine, quality results and name handling."""

import hashlib
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from src.application.ports import (
    PublishResult,
    RejectedRow,
    RowBatch,
    RowParserPort,
    StoredPayload,
)
from src.domain.fixtures import normalise_name
from src.domain.providers import priority_rank

# One lock for every silver writer: they all create teams or players.
SILVER_LOCK_KEY = int.from_bytes(
    hashlib.sha256(b"silver\0fixtures").digest()[:8], "big", signed=True
)


def insert(table: str, columns: Sequence[str], suffix: str = "") -> Any:
    names = ", ".join(columns)
    values = ", ".join(f":{column}" for column in columns)
    return text(f"INSERT INTO {table} ({names}) VALUES ({values}) {suffix}")


def execute_many(connection: Connection, statement: Any, rows: list[dict]) -> None:
    if rows:
        connection.execute(statement, rows)


def known_ids(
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


def create_entities(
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
        insert(f"silver.{entity}s", columns),
        [{f"{entity}_id": created[key], **row} for key, row in rows.items()],
    )
    connection.execute(
        insert(
            f"silver.{entity}_external_ids",
            ("provider", "external_id", f"{entity}_id"),
        ),
        [
            {"provider": provider, "external_id": key, f"{entity}_id": entity_id}
            for key, entity_id in created.items()
        ],
    )
    return created


# Rows these rules rejected may pass once something else has been linked.
_RECOVERABLE = ["DQ_TEAM_MATCH", "DQ_FIXTURE_MATCH", "DQ_LEAGUE"]
# A transformed payload p is pending again while it holds such rows and links
# have been made since.
_RETRY = (
    "EXISTS (SELECT 1 FROM metadata.payload_transforms t "
    "JOIN bronze.quarantine q ON q.payload_id = t.payload_id "
    "AND q.parser_version = t.parser_version "
    "WHERE t.payload_id = p.payload_id AND t.parser_version = :version "
    "AND q.resolved_at IS NULL AND q.rule_id = ANY(:recoverable) "
    "AND EXISTS (SELECT 1 FROM metadata.entity_links l "
    "WHERE l.created_at > t.processed_at))"
)


class PayloadStore:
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
                        "AND (NOT EXISTS (SELECT 1 FROM "
                        "metadata.payload_transforms t "
                        "WHERE t.payload_id = p.payload_id "
                        f"AND t.parser_version = :version) OR {_RETRY}) "
                        "ORDER BY observed_at, payload_id"
                    ),
                    {
                        "provider": provider,
                        "endpoint": endpoint,
                        "version": parser_version,
                        "recoverable": _RECOVERABLE,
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
        parser: RowParserPort,
        payload: StoredPayload,
        batch: RowBatch,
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
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": SILVER_LOCK_KEY}
            )
            done = connection.execute(
                text(
                    "SELECT 1 FROM metadata.payload_transforms p "
                    "WHERE p.payload_id = :id AND p.parser_version = :version "
                    f"AND NOT {_RETRY}"
                ),
                {
                    "id": payload.payload_id,
                    "version": parser.version,
                    "recoverable": _RECOVERABLE,
                },
            ).first()
            if done:
                return None
            created, added, reviews, rejected = self._write(
                connection, provider, parser, payload, batch
            )
            self._quarantine(connection, parser.version, payload, rejected)
            self._record_quality(connection, run_id, parser, batch, rejected)
            self._checkpoint(connection, run_id, parser.version, payload)
        return PublishResult(created, added, len(rejected), reviews)

    def _write(
        self,
        connection: Connection,
        provider: str,
        parser: RowParserPort,
        payload: StoredPayload,
        batch: Any,
    ) -> tuple[int, int, int, Sequence[RejectedRow]]:
        """Entities created, rows added, reviews opened and every rejection."""
        raise NotImplementedError

    def _publish_names(
        self,
        connection: Connection,
        entity: str,
        provider: str,
        observed_at: datetime,
        sightings: dict[tuple[str, str], datetime],
    ) -> tuple[dict[str, int], int]:
        """Teams and players. sightings maps (external id, name) to a kickoff.

        Returns ids by external id and how many entities are new. The current
        name is the one of the latest match, among the names of the highest
        priority provider that knows the entity.
        """
        first: dict[str, str] = {}
        for external, name in sightings:
            first.setdefault(external, name)
        ids = known_ids(connection, entity, provider, list(first))
        new = {key: {"name": name} for key, name in first.items() if key not in ids}
        ids |= create_entities(connection, entity, provider, new)
        table = f"{entity}_names"
        # A lower priority sighting of a name must not refresh a higher one.
        dates = ", ".join(
            f"{column} = CASE WHEN excluded.name_rank < {table}.name_rank "
            f"THEN excluded.{column} WHEN excluded.name_rank = {table}.name_rank "
            f"THEN greatest({table}.{column}, excluded.{column}) "
            f"ELSE {table}.{column} END"
            for column in ("latest_kickoff_at", "latest_observed_at")
        )
        execute_many(
            connection,
            insert(
                f"silver.{table}",
                (
                    f"{entity}_id",
                    "name",
                    "normalized_name",
                    "latest_kickoff_at",
                    "latest_observed_at",
                    "name_rank",
                ),
                f"ON CONFLICT ({entity}_id, name) DO UPDATE SET {dates}, "
                f"name_rank = least({table}.name_rank, excluded.name_rank)",
            ),
            [
                {
                    f"{entity}_id": ids[external],
                    "name": name,
                    "normalized_name": normalise_name(name),
                    "latest_kickoff_at": kickoff,
                    "latest_observed_at": observed_at,
                    "name_rank": priority_rank(provider),
                }
                for (external, name), kickoff in sightings.items()
            ],
        )
        connection.execute(
            text(
                f"UPDATE silver.{entity}s e SET name = n.name FROM ("
                f"SELECT DISTINCT ON ({entity}_id) {entity}_id, name "
                f"FROM silver.{table} WHERE {entity}_id = ANY(:ids) "
                f"ORDER BY {entity}_id, name_rank, latest_kickoff_at DESC, "
                "latest_observed_at DESC, name) n "
                f"WHERE e.{entity}_id = n.{entity}_id AND e.name <> n.name"
            ),
            {"ids": list(ids.values())},
        )
        return ids, len(new)

    def _open_reviews(
        self,
        connection: Connection,
        entity: str,
        ids: Any,
        payload_id: UUID,
        names: Sequence[str] | None = None,
    ) -> int:
        """Record same-name pairs once. Nothing is ever merged here.

        names, when given, restricts the normalised names that can open one.
        """
        table = f"{entity}_names" if entity in ("team", "player") else f"{entity}s"
        only = "" if names is None else "AND a.normalized_name = ANY(:names) "
        opened = connection.execute(
            text(
                "INSERT INTO metadata.mapping_reviews (entity_type, first_id, "
                "second_id, normalized_name, payload_id, created_at) "
                f"SELECT :entity, a.{entity}_id, b.{entity}_id, a.normalized_name, "
                f":payload_id, now() FROM silver.{table} a "
                f"JOIN silver.{table} b ON a.normalized_name = b.normalized_name "
                f"AND a.{entity}_id < b.{entity}_id "
                f"WHERE (a.{entity}_id = ANY(:ids) OR b.{entity}_id = ANY(:ids)) {only}"
                "ON CONFLICT (entity_type, first_id, second_id) DO NOTHING "
                "RETURNING review_id"
            ),
            {
                "entity": entity,
                "ids": list(ids),
                "payload_id": payload_id,
                "names": None if names is None else list(names),
            },
        )
        return len(opened.all())

    def _quarantine(
        self,
        connection: Connection,
        parser_version: str,
        payload: StoredPayload,
        rejected: Sequence[RejectedRow],
    ) -> None:
        # A retry keeps the rows that still fail and resolves the others.
        found = connection.execute(
            text(
                "SELECT quarantine_id, row_index, rule_id FROM bronze.quarantine "
                "WHERE payload_id = :id AND parser_version = :version "
                "AND resolved_at IS NULL"
            ),
            {"id": payload.payload_id, "version": parser_version},
        )
        unresolved = {(row, rule): number for number, row, rule in found}
        failing = {(r.row_index, r.rule_id) for r in rejected}
        connection.execute(
            text(
                "UPDATE bronze.quarantine SET resolved_at = clock_timestamp() "
                "WHERE quarantine_id = ANY(:ids)"
            ),
            {"ids": [n for key, n in unresolved.items() if key not in failing]},
        )
        execute_many(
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
                if (r.row_index, r.rule_id) not in unresolved
            ],
        )

    def _record_quality(
        self,
        connection: Connection,
        run_id: UUID,
        parser: RowParserPort,
        batch: RowBatch,
        rejected: Sequence[RejectedRow],
    ) -> None:
        """One row per rule and run, accumulated payload by payload.

        A rule of the writer itself, unknown to the parser, only appears when it
        fails.
        """
        failures = [r.rule_id for r in rejected]
        failures += [w.rule_id for w in batch.warnings]
        rules = {r.rule_id: "critical" for r in rejected} | dict(parser.rules)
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
                for rule_id, severity in rules.items()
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
                # Later than the links this same transaction made.
                "VALUES (:payload_id, :version, :run_id, clock_timestamp()) "
                "ON CONFLICT (payload_id, parser_version) DO UPDATE SET "
                "run_id = excluded.run_id, processed_at = excluded.processed_at"
            ),
            {
                "payload_id": payload.payload_id,
                "version": parser_version,
                "run_id": run_id,
            },
        )
