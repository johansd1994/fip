"""The live planner. Invented times; no clock, network or database."""

from datetime import UTC, date, datetime, timedelta

import pytest

from src.domain.live_plan import (
    MATCH_WINDOW,
    CloseDate,
    DateHistory,
    FetchCalendar,
    PollLive,
    Wait,
    WaitReason,
    WatchedMatch,
    plan,
)
from src.domain.quota import Attempt, Purpose, QuotaPolicy, UsageSnapshot, decide

DAY = date(2027, 1, 2)
NOON = datetime(2027, 1, 2, 12, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
HOUR = timedelta(hours=1)
POLICY = QuotaPolicy()


def at(hours=0.0, minutes=0.0):
    return NOON + timedelta(hours=hours, minutes=minutes)


def match(kickoff=NOON, status="NS", **changes):
    return WatchedMatch(kickoff, status, **changes)


def fetched(*times, day=DAY):
    return {day: DateHistory(successes=times or (NOON - HOUR,))}


def usage(*live, general=(), blocked_until=None):
    attempts = [Attempt(t, True, purpose=Purpose.LIVE) for t in live]
    attempts += [Attempt(t, True) for t in general]
    return UsageSnapshot(tuple(attempts), blocked_until)


def next_step(now, matches=(), history=None, used=None, policy=POLICY):
    return plan(
        now,
        list(matches),
        fetched() if history is None else history,
        used or usage(),
        policy,
    )


@pytest.mark.parametrize(
    "now,matches,history,action",
    [
        (at(), [], {}, FetchCalendar(DAY)),
        (at(), [match()], {}, FetchCalendar(DAY)),
        (at(), [match()], None, PollLive()),
        (at(-1), [match()], None, Wait(at(), WaitReason.NO_MATCHES)),
        # No matches today: nothing live, until the next date begins.
        (at(), [], None, Wait(at(12), WaitReason.NO_MATCHES)),
        (at(), [match(status="PST")], None, Wait(at(12), WaitReason.NO_MATCHES)),
        (at(), [match(status="CANC")], None, Wait(at(12), WaitReason.NO_MATCHES)),
        (at(1), [match(status="SUSP")], None, PollLive()),
        (at(1), [match(status="INT")], None, PollLive()),
        (at(2), [match(status="FT", finished_at=at(1.9))], None, CloseDate(DAY)),
        (at(2), [match(status="FT", confirmed=True)], None, Wait(at(12), "no_matches")),
    ],
)
def test_next_action(now, matches, history, action):
    assert next_step(now, matches, history).action == action


@pytest.mark.parametrize("status", ["NS", "1H", "SUSP", "INT"])
def test_the_window_ends_even_if_the_match_never_finishes(status):
    """Also a match that vanished from the live answer: unconfirmed, not finished."""
    end = NOON + MATCH_WINDOW
    before = next_step(end - MINUTE, [match(status=status)])
    assert before.action == PollLive()
    assert next_step(end, [match(status=status)]).action == CloseDate(DAY)


def test_one_close_per_date_is_enough():
    end = NOON + MATCH_WINDOW
    history = fetched(NOON - HOUR, end + MINUTE)
    found = next_step(end + 2 * MINUTE, [match(status="2H")], history)
    assert found.action == Wait(at(12), WaitReason.NO_MATCHES)


def test_a_failed_date_request_is_retried_a_bounded_number_of_times():
    def step(now, *failures):
        history = {DAY: DateHistory(failures=failures)}
        return next_step(now, [], history).action

    assert step(at(minutes=1), at()) == Wait(at(minutes=15), WaitReason.NO_MATCHES)
    assert step(at(minutes=15), at()) == FetchCalendar(DAY)
    three = (at(), at(minutes=15), at(minutes=30))
    assert step(at(2), *three) == Wait(at(12), WaitReason.NO_MATCHES)


def test_calendar_failures_do_not_use_up_the_retries_of_the_close():
    history = {
        DAY: DateHistory(successes=(at(-1),), failures=(at(-3), at(-2.5), at(-2.2)))
    }
    end = NOON + MATCH_WINDOW
    assert next_step(end, [match(status="2H")], history).action == CloseDate(DAY)


def test_a_match_that_crosses_midnight():
    kickoff = datetime(2027, 1, 2, 23, 0, tzinfo=UTC)
    tomorrow = date(2027, 1, 3)
    after = kickoff + 2 * HOUR
    matches = [match(kickoff, "2H")]
    history = fetched(kickoff - HOUR)
    assert next_step(after, matches, history).action == FetchCalendar(tomorrow)
    history |= fetched(after, day=tomorrow)
    assert next_step(after + MINUTE, matches, history).action == PollLive()
    closing = next_step(kickoff + MATCH_WINDOW, matches, history)
    assert closing.action == CloseDate(DAY)


def test_a_date_too_old_to_close_is_left_alone():
    old = match(NOON - timedelta(days=5), "2H")
    assert next_step(at(), [old]).action == Wait(at(12), WaitReason.NO_MATCHES)


def test_polls_are_never_closer_than_five_minutes():
    found = next_step(at(minutes=2), [match()], used=usage(at()))
    assert found.action == Wait(at(minutes=5), WaitReason.BETWEEN_POLLS)
    assert found.interval == 5 * MINUTE and found.next_poll_at == at(minutes=5)
    assert next_step(at(minutes=5), [match()], used=usage(at())).action == PollLive()


LONG_DAY = [match(at()), match(at(3)), match(at(6))]  # 9.5 hours covered


def test_a_long_day_stretches_the_interval():
    found = next_step(at(), LONG_DAY)
    assert found.action == PollLive()
    assert found.interval == timedelta(minutes=11.4)


def test_overlapping_matches_count_once():
    assert next_step(at(), LONG_DAY * 5).interval == timedelta(minutes=11.4)


def test_without_quota_it_waits_for_the_oldest_live_request():
    spent = usage(*(at(-10, -i) for i in range(50)))
    found = next_step(at(1), [match()], used=spent)
    assert found.action.reason is WaitReason.NO_QUOTA
    assert found.interval is None
    # Capped by the other things that happen first: here, the window end.
    assert found.action.until == NOON + MATCH_WINDOW


def test_a_provider_block_stops_both_purposes():
    until = at(minutes=30)
    found = next_step(at(), [match()], {}, usage(blocked_until=until))
    assert found.action == Wait(until, WaitReason.BLOCKED)


def test_without_general_quota_live_goes_on():
    spent = usage(general=[at(-10, -i) for i in range(40)])
    assert next_step(at(), [match()], {}, spent).action == PollLive()


def simulate(start, days, matches, policy=POLICY):
    """Drive the planner: every action succeeds at once and is recorded."""
    now, end = start, start + timedelta(days=days)
    attempts: list[Attempt] = []
    history: dict[date, DateHistory] = {}
    steps = 0
    while now < end:
        used = UsageSnapshot(
            tuple(a for a in attempts if a.attempted_at >= now - timedelta(days=1))
        )
        action = plan(now, matches, history, used, policy).action
        steps += 1
        assert steps < 5000, "a tight loop"
        if isinstance(action, Wait):
            assert action.until > now
            now = min(action.until, now + timedelta(minutes=1))
            steps -= 1
            continue
        purpose = Purpose.LIVE if action == PollLive() else Purpose.GENERAL
        assert decide(policy, used, now, purpose).allowed, "a denied request"
        attempts.append(Attempt(now, True, purpose=purpose))
        if not isinstance(action, PollLive):
            old = history.get(action.day, DateHistory())
            history[action.day] = DateHistory((*old.successes, now))
    return attempts, history


def busiest(attempts, purpose):
    times = [a.attempted_at for a in attempts if a.purpose is purpose]
    return max(sum(t <= u <= t + timedelta(days=1) for u in times) for t in times)


def days_of_matches(days, hours):
    return [match(at(24 * day + hour)) for day in range(days) for hour in hours]


def test_simulated_days_never_exceed_either_share():
    start = datetime(2027, 1, 2, 0, 0, tzinfo=UTC)
    matches = days_of_matches(3, (-2, 0, 3, 6, 9))
    attempts, history = simulate(start, 3, matches)
    assert busiest(attempts, Purpose.LIVE) <= 50
    assert busiest(attempts, Purpose.GENERAL) <= 40
    # A calendar and a close per date, and nothing more.
    assert {len(h.successes) for h in history.values()} <= {1, 2}
    first = [
        a.attempted_at
        for a in attempts
        if a.purpose is Purpose.LIVE and a.attempted_at.date() == DAY
    ]
    assert len(first) >= 45


def test_a_nine_hour_day_spends_fifty_polls_about_every_eleven_minutes():
    attempts, _ = simulate(at(), 0.5, LONG_DAY)
    polls = [a.attempted_at for a in attempts if a.purpose is Purpose.LIVE]
    assert len(polls) == 50
    gaps = [(b - a) / MINUTE for a, b in zip(polls, polls[1:], strict=False)]
    assert all(11.3 < gap < 11.5 for gap in gaps[:-1])
    assert polls[-1] < at(6) + MATCH_WINDOW


def test_without_matches_no_live_request_is_ever_made():
    attempts, _ = simulate(at(), 3, [])
    assert {a.purpose for a in attempts} == {Purpose.GENERAL}
    assert len(attempts) == 4  # one calendar per date touched


def test_a_restart_in_the_middle_of_a_day_repeats_nothing():
    matches = [match()]
    history = fetched(at(-6))
    used = usage(at(1), general=[at(-6)])
    found = plan(at(1, 2), matches, history, used, POLICY)
    assert found.action.reason is WaitReason.BETWEEN_POLLS
    assert plan(at(1, 2), matches, history, used, POLICY) == found
