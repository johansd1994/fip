"""Publish stored season payloads as canonical fixtures."""

from dataclasses import dataclass

from src.application.ports import (
    FixtureParserPort,
    RawPayloadStore,
    RunState,
    SilverStorePort,
)
from src.domain.fixtures import InvalidFixture


@dataclass(frozen=True)
class TransformReport:
    payloads: int
    fixtures_created: int
    revisions_added: int
    quarantined: int
    mapping_reviews: int
    warnings: int


class TransformFixtures:
    def __init__(
        self,
        runs: RawPayloadStore,
        silver: SilverStorePort,
        parser: FixtureParserPort,
    ) -> None:
        self._runs = runs
        self._silver = silver
        self._parser = parser

    def execute(self, provider: str, endpoint: str, command: str) -> TransformReport:
        run_id = self._runs.start_run(provider, command)
        payloads = created = revisions = quarantined = reviews = warnings = 0
        try:
            pending = self._silver.pending_payload_ids(
                provider, endpoint, self._parser.version
            )
            for payload_id in pending:
                payload = self._silver.load_payload(payload_id)
                batch = self._parser.parse(
                    payload.response, payload.params, payload.results
                )
                result = self._silver.publish(
                    run_id, provider, self._parser, payload, batch
                )
                if result is None:
                    continue
                payloads += 1
                created += result.fixtures_created
                revisions += result.revisions_added
                quarantined += result.quarantined
                reviews += result.mapping_reviews
                warnings += len(batch.warnings)
        except BaseException as error:
            self._runs.finish_run(
                run_id, RunState.FAILED, 0, revisions, type(error).__name__
            )
            raise
        state = RunState.FAILED if quarantined else RunState.SUCCEEDED
        error_code = InvalidFixture.__name__ if quarantined else None
        self._runs.finish_run(run_id, state, 0, revisions, error_code)
        return TransformReport(
            payloads, created, revisions, quarantined, reviews, warnings
        )
