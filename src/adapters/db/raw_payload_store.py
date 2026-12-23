import hashlib
import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Engine, text

from src.application.ports import RawPayload, RunState


def _canonical(value: object) -> str:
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

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def start_run(self, provider: str, command: str) -> UUID:
        run_id = uuid4()
        with self._engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO metadata.ingestion_runs "
                    "(run_id, provider, command, state, started_at) "
                    "VALUES (:run_id, :provider, :command, :state, now())"
                ),
                {
                    "run_id": run_id,
                    "provider": provider,
                    "command": command,
                    "state": RunState.RUNNING.value,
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
                    "finished_at = now(), request_count = :request_count, "
                    "stored_count = :stored_count, error_code = :error_code "
                    "WHERE run_id = :run_id"
                ),
                {
                    "run_id": run_id,
                    "state": state.value,
                    "request_count": request_count,
                    "stored_count": stored_count,
                    "error_code": error_code,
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

        Content that comes back after a different one is a new observation.
        """
        content = _canonical(payload.response)
        key = {
            "provider": payload.provider,
            "endpoint": payload.endpoint,
            "params": _canonical(dict(payload.params)),
        }
        digest = hashlib.sha256(content.encode()).hexdigest()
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
            # Among payloads of the same instant, an equal one wins the tie.
            repeated = connection.execute(
                text(
                    "SELECT sha256 = :sha256 FROM bronze.raw_payloads "
                    "WHERE provider = :provider AND endpoint = :endpoint "
                    "AND canonical_params = CAST(:params AS jsonb) "
                    "AND observed_at <= :observed_at "
                    "ORDER BY observed_at DESC, (sha256 = :sha256) DESC LIMIT 1"
                ),
                {**key, "observed_at": payload.observed_at, "sha256": digest},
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
        return True
