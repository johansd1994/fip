"""The synthetic match day, end to end, on a test database. Every team is invented."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from src.pipelines.live import cli
from tests.integration.test_live_store import rows, wipe
from tests.integration.test_live_worker import Clock, settings_for, worker_row
from tests.integration.test_quota_ledger import database  # noqa: F401

pytestmark = pytest.mark.integration

START = datetime(2027, 1, 2, 12, 0, tzinfo=UTC)
PROVIDER = "synthetic_replay"
# The number of each scripted match, the last two digits of its provider id.
GOAL, VAR, RED, ADDED, PENALTIES, SUSPENDED, STALE, NO_EVENTS = range(1, 9)


def external(number):
    return str(int(START.strftime("%Y%m%d")) * 100 + number)


def fresh(engine):  # noqa: F811
    wipe(engine)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE metadata.quota_ledger"))


# Whether the replayed day is what the database holds now.
_replayed = {"day": False}


def forget_day(engine):
    fresh(engine)
    _replayed["day"] = False


@pytest.fixture(scope="module", autouse=True)
def cleaned_after(database):  # noqa: F811
    yield
    forget_day(database[0])


@pytest.fixture
def day(database):  # noqa: F811
    """One replay, repeated only if a test emptied the database in between."""
    engine = database[0]
    if not _replayed["day"]:
        fresh(engine)
        clock = Clock(START)
        code = cli.main(
            ["replay"], settings=settings_for(engine), clock=clock, sleep=clock.sleep
        )
        assert code == 0
        _replayed["day"] = True
    return engine


def states(engine, number):
    return rows(
        engine,
        "SELECT s.* FROM silver.live_states s "
        "JOIN silver.fixture_external_ids e USING (fixture_id) "
        f"WHERE e.external_id = '{external(number)}' ORDER BY s.observed_at",
    )


def final(engine, number):
    [row] = rows(
        engine,
        "SELECT r.* FROM silver.current_fixture_revisions r "
        "JOIN silver.fixture_external_ids e USING (fixture_id) "
        f"WHERE e.external_id = '{external(number)}'",
    )
    return row


def score(row):
    return row["home_goals"], row["away_goals"]


def result(engine, number):
    row = final(engine, number)
    return row["status"], row["ft_home"], row["ft_away"]


def test_a_goal_is_seen_and_confirmed(day):
    seen = [score(s) for s in states(day, GOAL)]
    assert seen[0] == (0, 0) and seen[-1] == (1, 0)
    assert result(day, GOAL) == ("FT", 1, 0)


def test_a_disallowed_goal_is_marked_corrected(day):
    found = states(day, VAR)
    [corrected] = [s for s in found if s["score_corrected"]]
    assert score(corrected) == (0, 0)
    assert (1, 0) in [score(s) for s in found]
    assert result(day, VAR) == ("FT", 0, 0)


def test_a_red_card_is_counted(day):
    reds = [(s["home_red_cards"], s["away_red_cards"]) for s in states(day, RED)]
    assert reds[0] == (0, 0) and reds[-1] == (0, 1)
    assert result(day, RED) == ("FT", 0, 0)


def test_added_time_is_kept(day):
    extra = [
        s["extra"]
        for s in states(day, ADDED)
        if s["status"] == "2H" and s["elapsed"] == 90 and s["extra"] is not None
    ]
    assert extra and max(extra) >= 4
    assert result(day, ADDED) == ("FT", 1, 0)


def test_extra_time_and_penalties(day):
    assert {"ET", "P", "PEN"} <= {s["status"] for s in states(day, PENALTIES)}
    row = final(day, PENALTIES)
    assert (row["status"], row["ft_home"], row["ft_away"]) == ("PEN", 1, 1)
    assert (row["pen_home"], row["pen_away"]) == (4, 3)


def test_a_suspended_match_stays_unconfirmed(day):
    last = states(day, SUSPENDED)[-1]
    assert (last["status"], score(last)) == ("SUSP", (1, 0))
    assert result(day, SUSPENDED) == ("SUSP", None, None)


def test_a_late_answer_is_marked_and_a_repeated_one_adds_no_revision(day):
    found = states(day, STALE)
    assert any(s["minute_regressed"] for s in found)
    [row] = rows(
        day,
        "SELECT count(*) AS n FROM silver.live_observations o "
        "JOIN silver.fixture_external_ids e USING (fixture_id) "
        f"WHERE e.external_id = '{external(STALE)}'",
    )
    assert row["n"] > len(found)
    assert result(day, STALE) == ("FT", 0, 0)


def test_without_the_events_array_red_cards_stay_unknown(day):
    found = states(day, NO_EVENTS)
    assert found and {s["home_red_cards"] for s in found} == {None}
    assert result(day, NO_EVENTS) == ("FT", 0, 1)


def test_an_outage_is_recorded_and_survived(day):
    failed = rows(
        day,
        "SELECT DISTINCT error_code FROM metadata.ingestion_runs "
        "WHERE state = 'failed'",
    )
    assert {f["error_code"] for f in failed} == {
        "ProviderUnavailable",
        "ProviderHTTPError",
    }


def test_a_rate_limit_is_waited_out(day):
    [limited] = rows(
        day,
        "SELECT attempted_at, blocked_until FROM metadata.quota_ledger "
        "WHERE outcome = 'rate_limited'",
    )
    assert limited["blocked_until"] - limited["attempted_at"] == timedelta(minutes=10)
    later = rows(
        day,
        "SELECT min(attempted_at) AS at FROM metadata.quota_ledger "
        f"WHERE attempted_at > '{limited['attempted_at'].isoformat()}'",
    )
    assert later[0]["at"] >= limited["blocked_until"]


def test_an_empty_answer_in_mid_match_finishes_nothing(day):
    [empty] = rows(
        day,
        "SELECT min(observed_at) AS at FROM bronze.raw_payloads "
        "WHERE endpoint = 'fixtures/live' AND results = 0 "
        f"AND observed_at < '{(START + timedelta(hours=2)).isoformat()}'",
    )
    assert empty["at"] is not None
    after = [s for s in states(day, GOAL) if s["observed_at"] > empty["at"]]
    assert after and after[0]["status"] in ("1H", "HT", "2H")


def test_the_day_stays_within_the_quota(day):
    spent = {
        row["purpose"]: row["n"]
        for row in rows(
            day,
            "SELECT purpose, count(*) AS n FROM metadata.quota_ledger "
            "GROUP BY purpose",
        )
    }
    assert spent["general"] == 2  # the calendar and the close
    assert 30 <= spent["live"] <= 50


def test_everything_is_identifiable_as_synthetic(day):
    for table in ("metadata.quota_ledger", "bronze.raw_payloads"):
        assert rows(day, f"SELECT DISTINCT provider FROM {table}") == [
            {"provider": PROVIDER}
        ]
    providers = rows(day, "SELECT DISTINCT provider FROM silver.team_external_ids")
    assert providers == [{"provider": PROVIDER}]
    assert worker_row(day)["state"] == "stopped"


def test_the_next_replay_takes_a_later_day(day):
    assert cli._replay_start(day, START) == START + timedelta(days=2)


class Machine:
    """A monotonic clock that only its own sleeps move, however slow the host."""

    def __init__(self):
        self.now, self.naps = 0.0, []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.naps.append(seconds)
        self.now += seconds


def test_the_real_clock_can_be_accelerated(database, monkeypatch):  # noqa: F811
    engine, machine = database[0], Machine()
    forget_day(engine)
    monkeypatch.setattr(cli, "time", machine)
    try:
        code = cli.main(["replay", "--speed", "60"], settings=settings_for(engine))
        assert code == 0
        asked = rows(engine, "SELECT endpoint FROM metadata.quota_ledger")
        assert "fixtures/date" in {a["endpoint"] for a in asked}
        # Five simulated hours are five minutes, in beats of 30 s made 0.5 s.
        assert max(machine.naps) <= 0.5
        assert machine.now == pytest.approx(300, rel=0.01)
    finally:
        forget_day(engine)


def test_replay_refuses_a_database_that_is_not_for_tests(
    database, capsys  # noqa: F811
):
    # A name that does not exist: nothing real can be touched either way.
    url = database[0].url.set(database="football_replay_nope")
    settings = settings_for(database[0]).model_copy(
        update={"database_url": url.render_as_string(hide_password=False)}
    )
    assert cli.main(["replay"], settings=settings) == 2
    assert "_test" in capsys.readouterr().err
