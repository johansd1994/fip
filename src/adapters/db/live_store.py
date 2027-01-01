"""Live states, their observations and the changes they announce."""

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, RowMapping, text

from src.adapters.db.raw_payload_store import canonical_json
from src.adapters.db.silver_common import execute_many, insert, known_ids
from src.adapters.providers.api_football import LIVE_ENDPOINT
from src.application.ports import LiveReading, LiveRecord, LiveSighting
from src.domain.fixtures import Score
from src.domain.live import LiveContent, minute_regressed, score_corrected

# Every writer of metadata.live_changes holds this lock until it commits (the
# single live worker), so the order of the sequence is the order of the commits.
LIVE_LOCK_KEY = int.from_bytes(
    hashlib.sha256(b"silver\0live").digest()[:8], "big", signed=True
)

_CONTENT = (
    "status",
    "elapsed",
    "extra",
    "home_goals",
    "away_goals",
    "home_red_cards",
    "away_red_cards",
)
_STATE = (
    "fixture_id",
    "revision_no",
    "observed_at",
    "payload_id",
    *_CONTENT,
    "minute_regressed",
    "score_corrected",
)
# The payload in force at that instant. Bronze does not store a repeated answer
# again, so a later sighting points at the one that first held its content.
_PAYLOAD = """
SELECT payload_id FROM bronze.raw_payloads
WHERE provider = :provider AND endpoint = :endpoint
    AND canonical_params = CAST(:params AS jsonb) AND observed_at <= :observed_at
ORDER BY observed_at DESC
LIMIT 1
"""
# Per fixture, the state seen last before this instant, and the highest revision.
_PREVIOUS = f"""
SELECT DISTINCT ON (o.fixture_id) o.fixture_id, s.revision_no,
    {', '.join(f's.{column}' for column in _CONTENT)}
FROM silver.live_observations o
JOIN silver.live_states s USING (fixture_id, revision_no)
WHERE o.fixture_id = ANY(:ids) AND o.observed_at < :observed_at
ORDER BY o.fixture_id, o.observed_at DESC
"""


def _columns(content: LiveContent) -> dict[str, Any]:
    home_red, away_red = content.red_cards or (None, None)
    return {
        "status": content.status,
        "elapsed": content.elapsed,
        "extra": content.extra,
        "home_goals": content.score.home,
        "away_goals": content.score.away,
        "home_red_cards": home_red,
        "away_red_cards": away_red,
    }


def state_content(row: RowMapping) -> LiveContent:
    home, away = row["home_red_cards"], row["away_red_cards"]
    return LiveContent(
        row["status"],
        row["elapsed"],
        row["extra"],
        Score(row["home_goals"], row["away_goals"]),
        None if home is None else (home, away),
    )


class PostgresLiveStore:
    """LiveStorePort. The fixtures must already be in silver."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def record(self, sighting: LiveSighting) -> LiveRecord:
        # Each statement must see what the previous holder of the lock committed.
        with (
            self._engine.connect().execution_options(
                isolation_level="READ COMMITTED"
            ) as connection,
            connection.begin(),
        ):
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": LIVE_LOCK_KEY}
            )
            ids = known_ids(
                connection,
                "fixture",
                sighting.provider,
                [reading.external_id for reading in sighting.readings],
            )
            unknown = tuple(
                r.external_id for r in sighting.readings if r.external_id not in ids
            )
            fresh = self._unseen(connection, sighting, ids)
            added = self._write(connection, sighting, fresh) if fresh else 0
        return LiveRecord(len(fresh), added, unknown)

    def _unseen(
        self, connection: Connection, sighting: LiveSighting, ids: dict[str, int]
    ) -> dict[int, LiveReading]:
        """By fixture id, without what this same sighting already stored."""
        readings = {
            ids[r.external_id]: r for r in sighting.readings if r.external_id in ids
        }
        seen = connection.execute(
            text(
                "SELECT fixture_id FROM silver.live_observations "
                "WHERE fixture_id = ANY(:ids) AND observed_at = :observed_at"
            ),
            {"ids": list(readings), "observed_at": sighting.observed_at},
        ).scalars()
        for fixture_id in seen:
            del readings[fixture_id]
        return readings

    def _payload(self, connection: Connection, sighting: LiveSighting) -> UUID:
        found = connection.execute(
            text(_PAYLOAD),
            {
                "provider": sighting.provider,
                "endpoint": LIVE_ENDPOINT,
                "params": canonical_json(dict(sighting.params)),
                "observed_at": sighting.observed_at,
            },
        ).scalar()
        if found is None:
            raise LookupError("The live payload is not in bronze")
        return found

    def _write(
        self,
        connection: Connection,
        sighting: LiveSighting,
        readings: Mapping[int, LiveReading],
    ) -> int:
        """Returns the revisions added.

        A late sighting is compared with what was seen before it and stored, but
        the current state stays that of the latest observation.
        """
        payload_id = self._payload(connection, sighting)
        params = {"ids": list(readings), "observed_at": sighting.observed_at}
        previous = {
            row["fixture_id"]: row
            for row in connection.execute(text(_PREVIOUS), params).mappings()
        }
        highest: dict[int, int] = {
            fixture_id: revision
            for fixture_id, revision in connection.execute(
                text(
                    "SELECT fixture_id, max(revision_no) FROM silver.live_states "
                    "WHERE fixture_id = ANY(:ids) GROUP BY fixture_id"
                ),
                params,
            )
        }
        states: list[dict] = []
        observations: list[dict] = []
        for fixture_id, reading in readings.items():
            before = previous.get(fixture_id)
            old = None if before is None else state_content(before)
            seen = {"fixture_id": fixture_id, "observed_at": sighting.observed_at}
            if before is not None and old == reading.content:
                revision_no = before["revision_no"]
            else:
                revision_no = 1 + highest.get(fixture_id, 0)
                states.append(
                    {
                        **seen,
                        "revision_no": revision_no,
                        "payload_id": payload_id,
                        **_columns(reading.content),
                        "minute_regressed": old is not None
                        and minute_regressed(old, reading.content),
                        "score_corrected": old is not None
                        and score_corrected(old, reading.content),
                    }
                )
            observations.append({**seen, "revision_no": revision_no})
        execute_many(connection, insert("silver.live_states", _STATE), states)
        execute_many(
            connection,
            insert(
                "silver.live_observations",
                ("fixture_id", "observed_at", "revision_no"),
            ),
            observations,
        )
        self._announce(connection, states)
        return len(states)

    def _announce(self, connection: Connection, states: Sequence[dict]) -> None:
        execute_many(
            connection,
            text(
                "INSERT INTO metadata.live_changes (fixture_id, change_type) "
                "VALUES (:fixture_id, 'state')"
            ),
            [{"fixture_id": state["fixture_id"]} for state in states],
        )
