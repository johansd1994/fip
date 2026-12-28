"""The worker's guarantees that a database cannot be made to show on demand."""

import logging
from datetime import UTC, date, datetime, timedelta

from src.application.errors import ProviderUnavailable
from src.application.live_worker import (
    FeedAnswer,
    LiveWorker,
    StopReason,
    WorkerState,
)
from src.application.ports import FetchedPayload, LiveBatch
from src.domain.live_plan import DateHistory
from src.domain.quota import QuotaPolicy, UsageSnapshot

NOW = datetime(2027, 1, 2, 12, 0, tzinfo=UTC)


class Fakes:
    """Every port in one object; it remembers what was written."""

    name = "synthetic_replay"

    def __init__(self):
        self.now, self.locked = NOW, True
        self.saved, self.reports, self.finished, self.slept = [], [], [], []
        self.publish_error = None
        self.answered = {}
        self.answer = lambda: []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += timedelta(seconds=seconds)

    def held(self):
        return self.locked

    def day(self, day):
        rows = self.answer()
        return FeedAnswer(
            "fixtures/date",
            {"date": day.isoformat()},
            FetchedPayload(rows, len(rows), 1, self.now),
        )

    def live(self):
        raise AssertionError("there is no match to poll")

    def publish(self):
        if self.publish_error:
            raise self.publish_error

    def matches(self, since, until):
        return []

    def history(self, days):
        return dict(self.answered)

    def report(self, status):
        self.reports.append(status)

    def start_run(self, provider, command):
        return "run"

    def finish_run(self, run_id, state, requests, payloads, error_code=None):
        self.finished.append((state.value, error_code))

    def save(self, run_id, payload):
        self.saved.append(payload)
        day = date.fromisoformat(payload.params["date"])
        self.answered[day] = DateHistory((self.now,))
        return True


def worker(fakes, **changes):
    parts = dict(
        feed=fakes,
        raw=fakes,
        live=None,
        schedule=fakes,
        lock=fakes,
        publish_calendar=fakes.publish,
        parse_live=lambda response: LiveBatch((), ()),
        usage=UsageSnapshot,
        policy=QuotaPolicy(),
        clock=fakes.clock,
        sleep=fakes.sleep,
    )
    return LiveWorker(**(parts | changes))


def test_a_lock_lost_while_the_provider_answers_writes_nothing():
    fakes = Fakes()

    def answer():
        fakes.locked = False
        return []

    fakes.answer = answer
    assert worker(fakes).run(NOW + timedelta(hours=1)) is StopReason.LOCK_LOST
    assert fakes.saved == [] and fakes.finished == []
    assert [r.state for r in fakes.reports] == [WorkerState.ACTIVE]


def test_database_errors_back_off_up_to_a_quarter_of_an_hour():
    class Down(Exception):
        pass

    fakes = Fakes()
    fakes.publish_error = Down()
    waits = []
    subject = worker(fakes, transient=(Down,))
    survive = subject._survive

    def timed(error, until):
        began = fakes.now
        survive(error, until)
        waits.append((fakes.now - began).total_seconds())

    subject._survive = timed
    assert subject.run(NOW + timedelta(hours=2)) is StopReason.DEADLINE
    assert waits[:7] == [30, 60, 120, 240, 480, 900, 900]
    assert max(fakes.slept) <= 30
    assert {r.error_code for r in fakes.reports} == {"Down"}
    assert fakes.reports[-1].state is WorkerState.STOPPED


def test_ctrl_c_during_a_request_is_not_a_failed_attempt():
    fakes = Fakes()

    def answer():
        raise KeyboardInterrupt

    fakes.answer = answer
    assert worker(fakes).run() is StopReason.INTERRUPTED
    assert fakes.finished == [("stopped", "KeyboardInterrupt")]


def test_the_log_carries_names_and_counts_only(caplog):
    fakes = Fakes()
    fakes.answer = lambda: [{"team": "Deportivo Secreto"}]
    with caplog.at_level(logging.INFO, "src.application.live_worker"):
        worker(fakes).run(NOW + timedelta(seconds=10))
    assert '"event": "fetched"' in caplog.text and "Secreto" not in caplog.text


class Down(Exception):
    pass


def backoffs(subject, fakes):
    """The length of every backoff the worker makes."""
    waits, survive = [], subject._survive

    def timed(error, until):
        began = fakes.now
        survive(error, until)
        waits.append((fakes.now - began).total_seconds())

    subject._survive = timed
    return waits


def test_a_database_failure_is_forgotten_by_the_next_completed_turn():
    fakes = Fakes()
    fakes.answered[NOW.date()] = DateHistory((NOW,))  # nothing left to ask
    outcomes = iter([Down(), None, Down()])

    def publish():
        error = next(outcomes, None)
        if error:
            raise error

    subject = worker(fakes, transient=(Down,), publish_calendar=publish)
    waits = backoffs(subject, fakes)
    subject.run(NOW + timedelta(minutes=5))
    assert waits == [30, 30]
    codes = [r.error_code for r in fakes.reports]
    assert codes[:3] == ["Down", None, "Down"] and set(codes[3:]) == {None}


def test_a_provider_failure_is_kept_while_the_worker_only_waits():
    fakes = Fakes()

    def answer():
        fakes.answered[NOW.date()] = DateHistory((NOW,))  # the plan now waits
        raise ProviderUnavailable("synthetic")

    fakes.answer = answer
    worker(fakes).run(NOW + timedelta(minutes=5))
    waiting = [r for r in fakes.reports if r.state is WorkerState.PAUSED]
    assert len(waiting) > 5
    assert {r.error_code for r in waiting} == {"ProviderUnavailable"}
    assert fakes.reports[-1].error_code == "ProviderUnavailable"
