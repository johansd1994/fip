import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, text

from src.application.ports import RawPayload, RunState


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _lock_key(*parts: str) -> int:
    digest = hashlib.sha256("\0".join(("raw_payload", *parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


class PostgresRawPayloadStore:
    """Every method is its own transaction, so a crash loses at most one payload."""

    def __init__(
        self, engine: Engine, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._engine = engine
        # Times the runs; without one, the database clock does.
        self._clock = clock

    def _now(self) -> datetime | None:
        return None if self._clock is None else self._clock()

    def start_run(self, provider: str, command: str) -> UUID:
        run_id = uuid4()
        with self._engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO metadata.ingestion_runs "
                    "(run_id, provider, command, state, started_at) "
                    "VALUES (:run_id, :provider, :command, :state, "
                    "coalesce(:at, now()))"
                ),
                {
                    "run_id": run_id,
                    "provider": provider,
                    "command": command,
                    "state": RunState.RUNNING.value,
                    "at": self._now(),
                },
            )
        return run_id

    def finish_run(
        self,
        run_id: UUID,
        state: RunState,
        request_count: int,
        stored_count: int,
        error_code: str | None = None,
    ) -> None:
        with self._engine.begin() as connection:
            result = connection.execute(
                text(
                    "UPDATE metadata.ingestion_runs SET state = :state, "
                    "finished_at = coalesce(:at, now()), request_count = :request_count, "
                    "stored_count = :stored_count, error_code = :error_code "
                    "WHERE run_id = :run_id"
                ),
                {
                    "run_id": run_id,
                    "state": state.value,
                    "request_count": request_count,
                    "stored_count": stored_count,
                    "error_code": error_code,
                    "at": self._now(),
                },
            )
            if result.rowcount != 1:
                raise LookupError("Unknown ingestion run")

    def stored_params(self, provider: str, endpoint: str) -> list[dict[str, Any]]:
        with self._engine.connect() as connection:
            return list(
                connection.execute(
                    text(
                        "SELECT DISTINCT canonical_params FROM bronze.raw_payloads "
                        "WHERE provider = :provider AND endpoint = :endpoint"
                    ),
                    {"provider": provider, "endpoint": endpoint},
                ).scalars()
            )

    def save(self, run_id: UUID, payload: RawPayload) -> bool:
        """Store the payload unless it repeats what was last observed before it.

        Content that comes back after a different one is a new observation. So
        is content seen again after the instant of a payload that arrives late:
        it is stored once more, at the first such instant.
        """
        content = canonical_json(payload.response)
        key = {
            "provider": payload.provider,
            "endpoint": payload.endpoint,
            "params": canonical_json(dict(payload.params)),
        }
        digest = hashlib.sha256(content.encode()).hexdigest()
        observation = {
            **key,
            "observed_at": payload.observed_at,
            "sha256": digest,
            "run_id": run_id,
        }
        # The previous payload must be read after waiting for the lock, which
        # needs READ COMMITTED (as in the quota ledger).
        with (
            self._engine.connect().execution_options(
                isolation_level="READ COMMITTED"
            ) as connection,
            connection.begin(),
        ):
            connection.execute(
                text("SELECT pg_advisory_xact_lock(:lock)"),
                {"lock": _lock_key(*key.values())},
            )
            # An observation already on record is a re-import.
            recorded = connection.execute(
                text(
                    "INSERT INTO bronze.raw_observations (provider, endpoint, "
                    "canonical_params, observed_at, sha256, run_id) VALUES "
                    "(:provider, :endpoint, CAST(:params AS jsonb), :observed_at, "
                    ":sha256, :run_id) ON CONFLICT DO NOTHING RETURNING 1"
                ),
                observation,
            ).scalar()
            if not recorded:
                return False
            # Among payloads of the same instant, an equal one wins the tie.
            repeated = connection.execute(
                text(
                    "SELECT sha256 = :sha256 FROM bronze.raw_payloads "
                    "WHERE provider = :provider AND endpoint = :endpoint "
                    "AND canonical_params = CAST(:params AS jsonb) "
                    "AND observed_at <= :observed_at "
                    "ORDER BY observed_at DESC, (sha256 = :sha256) DESC LIMIT 1"
                ),
                observation,
            ).scalar()
            if repeated:
                return False
            connection.execute(
                text(
                    "INSERT INTO bronze.raw_payloads (payload_id, run_id, provider, "
                    "endpoint, canonical_params, observed_at, source, sha256, "
                    "results, payload) VALUES (:payload_id, :run_id, :provider, "
                    ":endpoint, CAST(:params AS jsonb), :observed_at, :source, "
                    ":sha256, :results, CAST(:content AS jsonb))"
                ),
                {
                    **key,
                    "payload_id": uuid4(),
                    "run_id": run_id,
                    "observed_at": payload.observed_at,
                    "source": payload.source.value,
                    "sha256": digest,
                    "results": payload.results,
                    "content": content,
                },
            )
            self._restore_interrupted(connection, observation)
        return True

    def save_all(self, run_id: UUID, payloads: list[RawPayload]) -> None:
        """Bulk save of one provider's payloads observed now.

        For a caller that already holds a lock against other writers of these
        requests, gives only content that differs from their latest payload and
        observes nothing older than what is stored: none of the checks of save()
        apply, and thousands of them in one transaction would not finish.
        """
        rows = []
        for payload in payloads:
            content = canonical_json(payload.response)
            rows.append(
                {
                    "payload_id": uuid4(),
                    "run_id": run_id,
                    "provider": payload.provider,
                    "endpoint": payload.endpoint,
                    "params": canonical_json(dict(payload.params)),
                    "observed_at": payload.observed_at,
                    "source": payload.source.value,
                    "sha256": hashlib.sha256(content.encode()).hexdigest(),
                    "results": payload.results,
                    "content": content,
                }
            )
        if not rows:
            return
        with self._engine.begin() as connection:
            for statement in (
                "INSERT INTO bronze.raw_observations (provider, endpoint, "
                "canonical_params, observed_at, sha256, run_id) VALUES "
                "(:provider, :endpoint, CAST(:params AS jsonb), :observed_at, "
                ":sha256, :run_id)",
                "INSERT INTO bronze.raw_payloads (payload_id, run_id, provider, "
                "endpoint, canonical_params, observed_at, source, sha256, "
                "results, payload) VALUES (:payload_id, :run_id, :provider, "
                ":endpoint, CAST(:params AS jsonb), :observed_at, :source, "
                ":sha256, :results, CAST(:content AS jsonb))",
            ):
                connection.execute(text(statement), rows)

    def _restore_interrupted(
        self, connection: Connection, late: dict[str, Any]
    ) -> None:
        """Store again the content observed after a late payload, if any.

        Between a payload and the next one, every other observation on record
        repeats the content before it, which the late payload now hides.
        """
        connection.execute(
            text(
                "WITH resumed AS (SELECT observed_at, sha256 "
                "FROM bronze.raw_observations o "
                "WHERE provider = :provider AND endpoint = :endpoint "
                "AND canonical_params = CAST(:params AS jsonb) "
                "AND observed_at > :observed_at AND NOT EXISTS ("
                "SELECT 1 FROM bronze.raw_payloads n "
                "WHERE n.provider = o.provider AND n.endpoint = o.endpoint "
                "AND n.canonical_params = o.canonical_params "
                "AND n.observed_at > :observed_at "
                "AND n.observed_at <= o.observed_at) "
                "ORDER BY observed_at LIMIT 1) "
                "INSERT INTO bronze.raw_payloads (payload_id, run_id, provider, "
                "endpoint, canonical_params, observed_at, source, sha256, "
                "results, payload) "
                "SELECT :payload_id, :run_id, p.provider, p.endpoint, "
                "p.canonical_params, r.observed_at, p.source, p.sha256, "
                "p.results, p.payload FROM bronze.raw_payloads p "
                "JOIN resumed r USING (sha256) "
                "WHERE p.provider = :provider AND p.endpoint = :endpoint "
                "AND p.canonical_params = CAST(:params AS jsonb) "
                "AND p.observed_at < r.observed_at "
                "ORDER BY p.observed_at DESC LIMIT 1"
            ),
            {**late, "payload_id": uuid4()},
        )
