"""Publish stored payloads into silver."""

from collections.abc import Sequence
from dataclasses import dataclass

from src.application.ports import (
    RawPayloadStore,
    RowParserPort,
    RunState,
    SilverStorePort,
)
from src.domain.fixtures import InvalidFixture


@dataclass(frozen=True)
class TransformReport:
    payloads: int
    created: int  # fixtures or players
    added: int  # revisions or rows
    quarantined: int
    mapping_reviews: int
    warnings: int


class TransformPayloads:
    """One run over the payloads of each parser's endpoint, in the given order."""

    def __init__(
        self,
        runs: RawPayloadStore,
        silver: SilverStorePort,
        parsers: Sequence[RowParserPort],
    ) -> None:
        self._runs = runs
        self._silver = silver
        self._parsers = parsers

    def execute(self, provider: str, command: str) -> TransformReport:
        run_id = self._runs.start_run(provider, command)
        payloads = created = added = quarantined = reviews = warnings = 0
        try:
            for parser in self._parsers:
                pending = self._silver.pending_payload_ids(
                    provider, parser.endpoint, parser.version
                )
                for payload_id in pending:
                    payload = self._silver.load_payload(payload_id)
                    batch = parser.parse(
                        payload.response, payload.params, payload.results
                    )
                    result = self._silver.publish(
                        run_id, provider, parser, payload, batch
                    )
                    if result is None:
                        continue
                    payloads += 1
                    created += result.created
                    added += result.added
                    quarantined += result.quarantined
                    reviews += result.mapping_reviews
                    warnings += len(batch.warnings)
        except BaseException as error:
            self._runs.finish_run(
                run_id, RunState.FAILED, 0, added, type(error).__name__
            )
            raise
        state = RunState.FAILED if quarantined else RunState.SUCCEEDED
        error_code = InvalidFixture.__name__ if quarantined else None
        self._runs.finish_run(run_id, state, 0, added, error_code)
        return TransformReport(payloads, created, added, quarantined, reviews, warnings)
