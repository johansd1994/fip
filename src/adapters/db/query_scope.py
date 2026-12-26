"""The matches behind one answer: what freshness, as_of and source come from."""

from typing import Any

from sqlalchemy import Connection, text

from src.application.queries.common import CLOSED_STATUSES, Scope

# The provider is the one of the payload that produced the current revision.
FIXTURE_ROWS = """
silver.fixtures f
JOIN silver.seasons s ON s.season_id = f.season_id
JOIN silver.current_fixture_revisions r ON r.fixture_id = f.fixture_id
JOIN bronze.raw_payloads p ON p.payload_id = r.payload_id
"""


def read_scope(
    connection: Connection, where: str, params: dict[str, Any], outdated: str = "0"
) -> Scope:
    """where and outdated are SQL written here, never caller input."""
    row = connection.execute(
        text(
            "SELECT count(*), "
            "count(*) FILTER (WHERE r.status <> ALL(:closed)), "
            "min(r.kickoff_at) FILTER (WHERE r.status <> ALL(:closed)), "
            "max(r.observed_at), "
            "array_agg(DISTINCT p.provider), "
            f"{outdated} FROM {FIXTURE_ROWS} WHERE {where}"
        ),
        params | {"closed": sorted(CLOSED_STATUSES)},
    ).one()
    matches, open_matches, oldest, observed, providers, behind = row
    return Scope(
        matches, open_matches, oldest, observed, tuple(providers or ()), behind
    )
