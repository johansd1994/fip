"""Fixture transform use case over fakes. All data is synthetic."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from src.adapters.providers.api_football_fixtures import ApiFootballFixtureParser
from src.application.ports import PublishResult, RunState, StoredPayload
from src.application.transform_fixtures import TransformFixtures
from tests.fixture_rows import PARAMS, fixture_row

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)


def stored(*rows):
    return StoredPayload(uuid4(), NOW, PARAMS, len(rows), list(rows))


class Runs:
    def __init__(self):
        self.finished = []

    def start_run(self, provider, command):
        return uuid4()

    def finish_run(self, run_id, state, request_count, stored_count, error_code=None):
        self.finished.append((state, request_count, stored_count, error_code))


class Silver:
    def __init__(self, payloads, *, skip=(), error=None):
        self.payloads = payloads
        self.published = []
        self.skip = skip
        self.error = error

    def pending_payload_ids(self, provider, endpoint, parser_version):
        return [p.payload_id for p in self.payloads]

    def load_payload(self, payload_id):
        return next(p for p in self.payloads if p.payload_id == payload_id)

    def publish(self, run_id, provider, parser, payload, batch):
        if self.error:
            raise self.error
        if payload.payload_id in self.skip:
            return None
        self.published.append((payload, batch))
        count = len(batch.fixtures)
        return PublishResult(count, count, len(batch.rejected), 1)


def execute(silver, runs):
    use_case = TransformFixtures(runs, silver, ApiFootballFixtureParser())
    return use_case.execute("api_football", "fixtures", "transform fixtures")


def test_payloads_are_published_in_order_and_totalled():
    payloads = [
        stored(fixture_row()),
        stored(fixture_row(1001, round_name="Mystery"), "bad"),
    ]
    silver, runs = Silver(payloads), Runs()
    report = execute(silver, runs)
    assert [p for p, _ in silver.published] == payloads
    assert (
        report.payloads,
        report.fixtures_created,
        report.revisions_added,
        report.quarantined,
        report.mapping_reviews,
        report.warnings,
    ) == (2, 2, 2, 1, 2, 1)
    assert runs.finished == [(RunState.FAILED, 0, 2, "InvalidFixture")]


def test_a_clean_run_succeeds_and_skips_payloads_done_elsewhere():
    payloads = [stored(fixture_row())]
    runs = Runs()
    report = execute(Silver(payloads, skip={payloads[0].payload_id}), runs)
    assert (report.payloads, report.warnings) == (0, 0)
    assert runs.finished == [(RunState.SUCCEEDED, 0, 0, None)]


def test_a_failure_closes_the_run_and_propagates():
    runs = Runs()
    with pytest.raises(RuntimeError):
        execute(Silver([stored(fixture_row())], error=RuntimeError("secret")), runs)
    assert runs.finished == [(RunState.FAILED, 0, 0, "RuntimeError")]
