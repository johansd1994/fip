"""Pure quota rules over rolling windows (ADR 010 and 012)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from operator import attrgetter

FREE_PLAN_DAILY_LIMIT = 100
FREE_PLAN_PER_MINUTE_LIMIT = 10
DAILY_WINDOW = timedelta(hours=24)
MINUTE_WINDOW = timedelta(seconds=60)
# A timestamp exactly one window old still counts, so slots free one tick later.
_TICK = timedelta(microseconds=1)


class Purpose(StrEnum):
    """Who spends a request. Each has its own share of the daily budget."""

    LIVE = "live"
    GENERAL = "general"


class DenialReason(StrEnum):
    BLOCKED = "blocked"
    DAILY_BUDGET = "daily_budget"
    PER_MINUTE_BUDGET = "per_minute_budget"
    LIVE_BUDGET = "live_budget"
    GENERAL_BUDGET = "general_budget"
    PROVIDER_REMAINING = "provider_remaining"
    PROVIDER_MINUTE_REMAINING = "provider_minute_remaining"


class RequestOutcome(StrEnum):
    RESERVED = "reserved"
    SUCCESS = "success"
    HTTP_ERROR = "http_error"
    AUTH_ERROR = "auth_error"
    RATE_LIMITED = "rate_limited"
    QUOTA_EXHAUSTED = "quota_exhausted"
    PROVIDER_ERROR = "provider_error"
    CONTRACT_ERROR = "contract_error"
    TIMEOUT = "timeout"
    TRANSPORT_ERROR = "transport_error"


@dataclass(frozen=True)
class QuotaPolicy:
    daily_budget: int = 90
    per_minute_budget: int = 8
    # Part of the daily budget only live may spend; the rest is closed to it.
    live_reserve: int = 50

    def __post_init__(self) -> None:
        if not 0 <= self.daily_budget <= FREE_PLAN_DAILY_LIMIT:
            raise ValueError("daily_budget is outside the free plan limits")
        if not 0 <= self.per_minute_budget <= FREE_PLAN_PER_MINUTE_LIMIT:
            raise ValueError("per_minute_budget is outside the free plan limits")
        if not 0 <= self.live_reserve <= self.daily_budget:
            raise ValueError("live_reserve is outside the daily budget")

    def share(self, purpose: Purpose) -> int:
        if purpose is Purpose.LIVE:
            return self.live_reserve
        return self.daily_budget - self.live_reserve


@dataclass(frozen=True)
class Attempt:
    attempted_at: datetime
    resolved: bool
    daily_remaining: int | None = None
    minute_remaining: int | None = None
    purpose: Purpose = Purpose.GENERAL


@dataclass(frozen=True)
class UsageSnapshot:
    """Attempts covering at least the last 24h, plus any active block."""

    attempts: tuple[Attempt, ...] = ()
    blocked_until: datetime | None = None


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: DenialReason | None = None
    retry_at: datetime | None = None


def _provider_release(
    attempts: list[Attempt],
    window: timedelta,
    remaining_of: Callable[[Attempt], int | None],
    now: datetime,
) -> datetime | None:
    """When the latest in-window report is used up, the time it stops applying."""
    recent = [a for a in attempts if a.attempted_at >= now - window]
    reports = [
        (i, value)
        for i, a in enumerate(recent)
        if (value := remaining_of(a)) is not None
    ]
    if not reports:
        return None
    index, remaining = reports[-1]
    reported_at = recent[index].attempted_at
    # Ties in time are counted as "after", which is the conservative side.
    after = sum(
        1 for i, a in enumerate(recent) if i != index and a.attempted_at >= reported_at
    )
    older_unresolved = sum(
        1 for a in recent if a.attempted_at < reported_at and not a.resolved
    )
    if remaining > after + older_unresolved:
        return None
    return reported_at + window + _TICK


def decide(
    policy: QuotaPolicy,
    usage: UsageSnapshot,
    now: datetime,
    purpose: Purpose = Purpose.GENERAL,
) -> Decision:
    if now.utcoffset() != timedelta(0):
        raise ValueError("now must be an aware UTC datetime")

    denials: list[tuple[DenialReason, datetime | None]] = []
    if usage.blocked_until is not None and now < usage.blocked_until:
        denials.append((DenialReason.BLOCKED, usage.blocked_until))

    attempts = sorted(usage.attempts, key=lambda item: item.attempted_at)
    own = [a for a in attempts if a.purpose is purpose]
    share_reason = (
        DenialReason.LIVE_BUDGET
        if purpose is Purpose.LIVE
        else DenialReason.GENERAL_BUDGET
    )
    # The share comes last: when a global rule releases at the same time, the
    # global one is the limit worth reporting.
    for reason, budget, window, counted in (
        (DenialReason.DAILY_BUDGET, policy.daily_budget, DAILY_WINDOW, attempts),
        (
            DenialReason.PER_MINUTE_BUDGET,
            policy.per_minute_budget,
            MINUTE_WINDOW,
            attempts,
        ),
        (share_reason, policy.share(purpose), DAILY_WINDOW, own),
    ):
        used = [a.attempted_at for a in counted if a.attempted_at >= now - window]
        if budget == 0:
            denials.append((reason, None))
        elif len(used) >= budget:
            denials.append((reason, used[len(used) - budget] + window + _TICK))

    for reason, window, remaining_of in (
        (
            DenialReason.PROVIDER_REMAINING,
            DAILY_WINDOW,
            attrgetter("daily_remaining"),
        ),
        (
            DenialReason.PROVIDER_MINUTE_REMAINING,
            MINUTE_WINDOW,
            attrgetter("minute_remaining"),
        ),
    ):
        release = _provider_release(attempts, window, remaining_of, now)
        if release is not None:
            denials.append((reason, release))

    if not denials:
        return Decision(True)
    # Report the rule that releases last; a missing retry_at never releases.
    reason, retry_at = max(denials, key=lambda d: (d[1] is None, d[1] or now))
    return Decision(False, reason, retry_at)
