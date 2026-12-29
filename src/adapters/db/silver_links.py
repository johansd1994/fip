"""What was matched across providers, and where they disagree."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Connection

from src.adapters.db.silver_common import execute_many, insert

# (fixture_id, field, stored value, incoming value)
Discrepancy = tuple[int, str, str | None, str | None]


@dataclass(frozen=True)
class EntityLink:
    """A provider id for an entity that already exists."""

    entity: str
    external_id: str
    entity_id: int
    method: str
    evidence: dict[str, Any]  # counts and ids only, never provider data


def link_entities(
    connection: Connection, provider: str, links: Sequence[EntityLink]
) -> None:
    """Maps each id and records why. The caller holds SILVER_LOCK_KEY."""
    for link in links:
        connection.execute(
            insert(
                f"silver.{link.entity}_external_ids",
                ("provider", "external_id", f"{link.entity}_id"),
            ),
            {
                "provider": provider,
                "external_id": link.external_id,
                f"{link.entity}_id": link.entity_id,
            },
        )
    execute_many(
        connection,
        insert(
            "metadata.entity_links",
            (
                "provider",
                "entity_type",
                "external_id",
                "entity_id",
                "method",
                "evidence",
            ),
        ),
        [
            {
                "provider": provider,
                "entity_type": link.entity,
                "external_id": link.external_id,
                "entity_id": link.entity_id,
                "method": link.method,
                "evidence": json.dumps(link.evidence),
            }
            for link in links
        ],
    )


def record_discrepancies(
    connection: Connection,
    provider: str,
    payload_id: UUID,
    found: Sequence[Discrepancy],
) -> None:
    columns = (
        "fixture_id",
        "provider",
        "payload_id",
        "field",
        "stored_value",
        "incoming_value",
    )
    execute_many(
        connection,
        insert(
            "metadata.source_discrepancies",
            columns,
            "ON CONFLICT (fixture_id, provider, payload_id, field) DO NOTHING",
        ),
        [
            dict(zip(columns, (row[0], provider, payload_id, *row[1:]), strict=True))
            for row in found
        ],
    )
