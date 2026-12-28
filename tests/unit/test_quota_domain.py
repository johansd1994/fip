from datetime import UTC, datetime, timedelta

import pytest

from src.config.settings import Settings
from src.domain.quota import (
    FREE_PLAN_DAILY_LIMIT,
    FREE_PLAN_PER_MINUTE_LIMIT,
    Attempt,
    DenialReason,
    Purpose,
    QuotaPolicy,
    UsageSnapshot,
    decide,
)

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)  # synthetic
DAY = timedelta(hours=24)
MINUTE = timedelta(seconds=60)
TICK = timedelta(microseconds=1)


def usage(*ages, blocked_until=None):
    return UsageSnapshot(
        attempts=tuple(Attempt(NOW - age, resolved=True) for age in ages),
        blocked_until=blocked_until,
    )


def test_plan_limits_and_defaults():
    assert (FREE_PLAN_DAILY_LIMIT, FREE_PLAN_PER_MINUTE_LIMIT) == (100, 10)
    assert QuotaPolicy() == QuotaPolicy(90, 8, 50)


@pytest.mark.parametrize("daily,minute", [(-1, 8), (101, 8), (90, -1), (90, 11)])
def test_policy_rejects_out_of_range_budgets(daily, minute):
    with pytest.raises(ValueError):
        QuotaPolicy(daily, minute)


@pytest.mark.parametrize(
    "field,value",
    [("api_football_daily_budget", 101), ("api_football_per_minute_budget", 11)],
)
def test_settings_reject_budgets_above_plan(field, value):
    with pytest.raises(ValueError):
        Settings(_env_file=None, **{field: value})


def test_empty_usage_is_allowed():
    decision = decide(QuotaPolicy(), usage(), NOW)
    assert decision.allowed and decision.reason is None and decision.retry_at is None


def test_naive_now_is_rejected():
    with pytest.raises(ValueError):
        decide(QuotaPolicy(), usage(), NOW.replace(tzinfo=None))


@pytest.mark.parametrize("policy", [QuotaPolicy(0, 8, 0), QuotaPolicy(90, 0)])
def test_zero_budget_always_denies_without_retry(policy):
    decision = decide(policy, usage(), NOW)
    assert not decision.allowed and decision.retry_at is None


@pytest.mark.parametrize(
    "policy,window,reason",
    [
        (QuotaPolicy(2, 8, 0), DAY, DenialReason.DAILY_BUDGET),
        (QuotaPolicy(90, 2), MINUTE, DenialReason.PER_MINUTE_BUDGET),
    ],
)
def test_window_boundary_is_conservative(policy, window, reason):
    exactly = usage(window, timedelta(seconds=1))
    decision = decide(policy, exactly, NOW)
    assert (decision.allowed, decision.reason) == (False, reason)
    assert decision.retry_at == NOW + TICK
    assert decide(policy, exactly, decision.retry_at).allowed


def test_retry_at_frees_a_slot_when_usage_exceeds_budget():
    snapshot = usage(*(timedelta(seconds=s) for s in (50, 40, 30)))
    decision = decide(QuotaPolicy(90, 2), snapshot, NOW)
    assert decision.retry_at == NOW - timedelta(seconds=40) + MINUTE + TICK


def test_latest_release_wins_when_several_rules_deny():
    snapshot = usage(timedelta(seconds=1), blocked_until=NOW + timedelta(seconds=5))
    decision = decide(QuotaPolicy(1, 8, 0), snapshot, NOW)
    assert decision.reason is DenialReason.DAILY_BUDGET
    assert decision.retry_at == NOW + DAY - timedelta(seconds=1) + TICK


def test_blocked_until():
    until = NOW + timedelta(seconds=30)
    decision = decide(QuotaPolicy(), usage(blocked_until=until), NOW)
    assert (decision.reason, decision.retry_at) == (DenialReason.BLOCKED, until)
    assert decide(QuotaPolicy(), usage(blocked_until=until), until).allowed


def reported(remaining, *, after=0, older_unresolved=0, age=timedelta(hours=1)):
    attempts = [Attempt(NOW - age, resolved=True, daily_remaining=remaining)]
    attempts += [Attempt(NOW - age + MINUTE * (i + 1), True) for i in range(after)]
    attempts += [
        Attempt(NOW - age - MINUTE * (i + 1), resolved=False)
        for i in range(older_unresolved)
    ]
    return UsageSnapshot(attempts=tuple(attempts))


@pytest.mark.parametrize(
    "snapshot,allowed",
    [
        (reported(0), False),
        (reported(1), True),
        (reported(2, after=1), True),
        (reported(2, after=2), False),
        (reported(2, older_unresolved=2), False),
        (reported(2, after=1, older_unresolved=1), False),
        (reported(0, age=DAY), False),
        (reported(0, age=DAY + TICK), True),
    ],
)
def test_provider_reported_remaining(snapshot, allowed):
    decision = decide(QuotaPolicy(), snapshot, NOW)
    assert decision.allowed is allowed
    if not allowed:
        assert decision.reason is DenialReason.PROVIDER_REMAINING


def test_only_the_latest_report_counts():
    snapshot = UsageSnapshot(
        attempts=(
            Attempt(NOW - MINUTE * 5, True, daily_remaining=0),
            Attempt(NOW - MINUTE * 2, True, daily_remaining=50),
        )
    )
    assert decide(QuotaPolicy(), snapshot, NOW).allowed


def simulate(policy, days, step):
    """Greedy synthetic caller: retries as soon as the guard says it may."""
    now, end, sent = NOW, NOW + DAY * days, []
    while now < end:
        recent = tuple(Attempt(t, True) for t in sent if t >= now - DAY)
        decision = decide(policy, UsageSnapshot(attempts=recent), now)
        if decision.allowed:
            sent.append(now)
            now += step
        else:
            now = decision.retry_at
    return sent


@pytest.mark.parametrize("step", [timedelta(seconds=1), timedelta(minutes=7)])
def test_no_fixed_period_exceeds_budgets_for_any_reset_offset(step):
    sent = simulate(QuotaPolicy(live_reserve=0), days=4, step=step)
    assert len(sent) > 270

    def worst(period, offset):
        buckets: dict[int, int] = {}
        for moment in sent:
            bucket = (moment - NOW - offset) // period
            buckets[bucket] = buckets.get(bucket, 0) + 1
        return max(buckets.values())

    for minutes in range(0, 24 * 60, 7):
        assert worst(DAY, timedelta(minutes=minutes)) <= 90
    for seconds in range(60):
        assert worst(MINUTE, timedelta(seconds=seconds, milliseconds=500)) <= 8
    # Windows anchored on each attempt cover the worst case of every other offset.
    for start in sent:
        assert sum(start <= t < start + DAY for t in sent) <= 90
        assert sum(start <= t < start + MINUTE for t in sent) <= 8


def minute_reported(remaining, *, after=0, older_unresolved=0, age=None):
    age = timedelta(seconds=30) if age is None else age
    second = timedelta(seconds=1)
    attempts = [Attempt(NOW - age, resolved=True, minute_remaining=remaining)]
    attempts += [Attempt(NOW - age + second * (i + 1), True) for i in range(after)]
    attempts += [
        Attempt(NOW - age - second * (i + 1), resolved=False)
        for i in range(older_unresolved)
    ]
    return UsageSnapshot(attempts=tuple(attempts))


@pytest.mark.parametrize(
    "snapshot,allowed",
    [
        (minute_reported(0), False),
        (minute_reported(1), True),
        (minute_reported(2, after=1), True),
        (minute_reported(2, after=2), False),
        (minute_reported(2, older_unresolved=2), False),
        (minute_reported(2, after=1, older_unresolved=1), False),
        (minute_reported(0, age=MINUTE), False),
        (minute_reported(0, age=MINUTE + TICK), True),
    ],
)
def test_provider_reported_minute_remaining(snapshot, allowed):
    decision = decide(QuotaPolicy(), snapshot, NOW)
    assert decision.allowed is allowed
    if not allowed:
        assert decision.reason is DenialReason.PROVIDER_MINUTE_REMAINING


def test_minute_report_releases_one_window_after_the_reported_attempt():
    snapshot = minute_reported(0)
    decision = decide(QuotaPolicy(), snapshot, NOW)
    assert decision.retry_at == NOW - timedelta(seconds=30) + MINUTE + TICK
    assert decide(QuotaPolicy(), snapshot, decision.retry_at).allowed


def test_only_the_latest_minute_report_counts():
    snapshot = UsageSnapshot(
        attempts=(
            Attempt(NOW - timedelta(seconds=30), True, minute_remaining=0),
            Attempt(NOW - timedelta(seconds=10), True, minute_remaining=5),
        )
    )
    assert decide(QuotaPolicy(), snapshot, NOW).allowed


def spent(live=0, general=0):
    """Synthetic attempts an hour old, so only the daily window sees them."""
    purposes = [Purpose.LIVE] * live + [Purpose.GENERAL] * general
    return UsageSnapshot(
        attempts=tuple(
            Attempt(NOW - timedelta(hours=1, seconds=i), True, purpose=purpose)
            for i, purpose in enumerate(purposes)
        )
    )


@pytest.mark.parametrize("daily,reserve", [(90, -1), (90, 91), (40, 50)])
def test_the_live_reserve_fits_in_the_daily_budget(daily, reserve):
    with pytest.raises(ValueError):
        QuotaPolicy(daily, 8, reserve)


@pytest.mark.parametrize(
    "snapshot,purpose,reason",
    [
        (spent(live=49), Purpose.LIVE, None),
        (spent(live=50), Purpose.LIVE, DenialReason.LIVE_BUDGET),
        (spent(live=50), Purpose.GENERAL, None),
        (spent(general=39), Purpose.GENERAL, None),
        (spent(general=40), Purpose.GENERAL, DenialReason.GENERAL_BUDGET),
        (spent(general=40), Purpose.LIVE, None),
        # Both are full: the live share frees later than the global window.
        (spent(live=50, general=40), Purpose.LIVE, DenialReason.LIVE_BUDGET),
        (spent(live=50, general=40), Purpose.GENERAL, DenialReason.DAILY_BUDGET),
    ],
)
def test_neither_purpose_uses_the_share_of_the_other(snapshot, purpose, reason):
    decision = decide(QuotaPolicy(), snapshot, NOW, purpose)
    assert (decision.allowed, decision.reason) == (reason is None, reason)


def test_the_general_purpose_is_the_default():
    decision = decide(QuotaPolicy(), spent(general=40), NOW)
    assert decision.reason is DenialReason.GENERAL_BUDGET


def test_a_full_share_frees_when_its_own_oldest_attempt_leaves_the_window():
    snapshot = UsageSnapshot(
        attempts=(
            # An older attempt of the other purpose frees nothing of this share.
            Attempt(NOW - timedelta(hours=20), True, purpose=Purpose.GENERAL),
            Attempt(NOW - timedelta(hours=3), True, purpose=Purpose.LIVE),
            Attempt(NOW - timedelta(hours=2), True, purpose=Purpose.LIVE),
        )
    )
    policy = QuotaPolicy(90, 8, 2)
    decision = decide(policy, snapshot, NOW, Purpose.LIVE)
    assert decision.reason is DenialReason.LIVE_BUDGET
    assert decision.retry_at == NOW - timedelta(hours=3) + DAY + TICK
    assert decide(policy, snapshot, decision.retry_at, Purpose.LIVE).allowed


@pytest.mark.parametrize(
    "policy,purpose,reason",
    [
        (QuotaPolicy(90, 8, 0), Purpose.LIVE, DenialReason.LIVE_BUDGET),
        (QuotaPolicy(90, 8, 90), Purpose.GENERAL, DenialReason.GENERAL_BUDGET),
    ],
)
def test_an_empty_share_never_releases(policy, purpose, reason):
    decision = decide(policy, usage(), NOW, purpose)
    assert not decision.allowed
    assert (decision.reason, decision.retry_at) == (reason, None)


@pytest.mark.parametrize("purpose", list(Purpose))
def test_global_rules_apply_to_both_purposes(purpose):
    until = NOW + timedelta(seconds=30)
    burst = usage(*(timedelta(seconds=s) for s in range(8)))
    for snapshot, reason in (
        (usage(blocked_until=until), DenialReason.BLOCKED),
        (burst, DenialReason.PER_MINUTE_BUDGET),
        (reported(0), DenialReason.PROVIDER_REMAINING),
    ):
        assert decide(QuotaPolicy(), snapshot, NOW, purpose).reason is reason


def test_the_live_reserve_is_a_validated_setting():
    assert Settings(_env_file=None).api_football_live_reserve == 50
    for value in (-1, 91):
        with pytest.raises(ValueError):
            Settings(_env_file=None, api_football_live_reserve=value)


@pytest.mark.parametrize("budget,reserve", [(40, 40), (0, 0), (90, 50)])
def test_an_unset_reserve_follows_a_small_budget(budget, reserve, monkeypatch):
    monkeypatch.delenv("API_FOOTBALL_LIVE_RESERVE", raising=False)
    settings = Settings(_env_file=None, api_football_daily_budget=budget)
    assert settings.api_football_live_reserve == reserve


@pytest.mark.parametrize("budget,reserve", [(40, 50), (0, 1), (30, 31)])
def test_an_explicit_reserve_above_the_budget_is_refused(budget, reserve):
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            api_football_daily_budget=budget,
            api_football_live_reserve=reserve,
        )


def test_an_explicit_reserve_within_the_budget_is_kept():
    settings = Settings(
        _env_file=None, api_football_daily_budget=40, api_football_live_reserve=10
    )
    assert settings.api_football_live_reserve == 10
