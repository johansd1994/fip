"""What the live worker should do next. Pure: no clock, network or database."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum

from src.domain.fixtures import FINISHED_STATUSES
from src.domain.quota import (
    DAILY_WINDOW,
    Decision,
    DenialReason,
    Purpose,
    QuotaPolicy,
    UsageSnapshot,
    decide,
)

# Longer than a match with extra time, penalties and stoppages.
MATCH_WINDOW = timedelta(hours=3, minutes=30)
MIN_INTERVAL = timedelta(minutes=5)
MAX_DATE_ATTEMPTS = 3
DATE_RETRY_DELAY = timedelta(minutes=15)
# How many days back a date is still closed, after the worker was off.
CLOSE_LOOKBACK = timedelta(days=2)
# Postponed, cancelled, abandoned, awarded or without a time: nothing to watch.
# Suspended and interrupted matches may resume, so the window bounds them.
NOT_PLAYED = frozenset({"PST", "CANC", "ABD", "AWD", "WO", "TBD"})
# Waking a moment early must not cost another round of waiting.
_SLACK = timedelta(seconds=1)


class WaitReason(StrEnum):
    NO_MATCHES = "no_matches"
    BETWEEN_POLLS = "between_polls"
    NO_QUOTA = "no_quota"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class WatchedMatch:
    kickoff: datetime  # UTC
    status: str  # the latest known, live or from the calendar
    finished_at: datetime | None = None  # when a live answer first said so
    confirmed: bool = False  # the calendar holds the final result


@dataclass(frozen=True)
class DateHistory:
    """What was asked for one UTC date."""

    successes: tuple[datetime, ...] = ()
    failures: tuple[datetime, ...] = ()


@dataclass(frozen=True)
class FetchCalendar:
    day: date


@dataclass(frozen=True)
class CloseDate:
    day: date


@dataclass(frozen=True)
class PollLive:
    pass


@dataclass(frozen=True)
class Wait:
    until: datetime
    reason: WaitReason


Action = FetchCalendar | CloseDate | PollLive | Wait


@dataclass(frozen=True)
class Plan:
    action: Action
    interval: timedelta | None = None  # between live polls, when there is one
    next_poll_at: datetime | None = None


def _over_at(match: WatchedMatch) -> datetime:
    """From when the match no longer needs watching."""
    if match.status in NOT_PLAYED:
        return match.kickoff
    end = match.kickoff + MATCH_WINDOW
    return end if match.finished_at is None else min(end, match.finished_at)


def _to_watch(match: WatchedMatch) -> bool:
    return not (
        match.confirmed
        or match.status in NOT_PLAYED
        or match.status in FINISHED_STATUSES
    )


def _next_midnight(now: datetime) -> datetime:
    return datetime.combine(now.date() + timedelta(days=1), time(), UTC)


def _cover(now: datetime, matches: Sequence[WatchedMatch]) -> timedelta:
    """Time still to watch today; overlapping matches count once."""
    midnight = _next_midnight(now)
    total, reached = timedelta(), now
    for start, end in sorted(
        (match.kickoff, _over_at(match))
        for match in matches
        if _to_watch(match) and match.kickoff < midnight
    ):
        if end > reached:
            total += end - max(start, reached)
            reached = end
    return total


def _retry_at(now: datetime, failures: Sequence[datetime]) -> datetime | None:
    """When a date may be asked for again; None when the attempts ran out."""
    if len(failures) >= MAX_DATE_ATTEMPTS:
        return None
    return max(failures) + DATE_RETRY_DELAY if failures else now


def _date_requests(
    now: datetime,
    matches: Sequence[WatchedMatch],
    history: Mapping[date, DateHistory],
) -> list[tuple[FetchCalendar | CloseDate, datetime]]:
    """The date requests still owed, in order, and from when each may be sent."""
    today = now.date()
    wanted: list[tuple[FetchCalendar | CloseDate, Sequence[datetime]]] = []
    asked = history.get(today, DateHistory())
    if not asked.successes:
        wanted.append((FetchCalendar(today), asked.failures))
    day = today - CLOSE_LOOKBACK
    while day <= today:
        played = [
            m for m in matches if m.kickoff.date() == day and m.status not in NOT_PLAYED
        ]
        if not all(m.confirmed for m in played):
            over = max(map(_over_at, played))
            asked = history.get(day, DateHistory())
            if over <= now and not any(at >= over for at in asked.successes):
                # Only failures of the close count against it.
                failures = [at for at in asked.failures if at >= over]
                wanted.append((CloseDate(day), failures))
        day += timedelta(days=1)
    return [
        (action, at)
        for action, failures in wanted
        if (at := _retry_at(now, failures)) is not None
    ]


def _live_left(now: datetime, usage: UsageSnapshot, policy: QuotaPolicy) -> int:
    """Live requests still available; slots that free up later are not counted."""
    recent = [a for a in usage.attempts if a.attempted_at >= now - DAILY_WINDOW]
    live = sum(a.purpose is Purpose.LIVE for a in recent)
    share = policy.share(Purpose.LIVE) - live
    return max(0, min(share, policy.daily_budget - len(recent)))


def _denied(decision: Decision) -> WaitReason:
    if decision.reason is DenialReason.BLOCKED:
        return WaitReason.BLOCKED
    if decision.reason is DenialReason.PER_MINUTE_BUDGET:
        return WaitReason.BETWEEN_POLLS
    return WaitReason.NO_QUOTA


def _poll_delay(
    now: datetime, cover: timedelta, left: int, usage: UsageSnapshot
) -> timedelta:
    """How long until the next poll is due."""
    last = max(
        (a.attempted_at for a in usage.attempts if a.purpose is Purpose.LIVE),
        default=None,
    )
    if last is None:
        return timedelta()
    elapsed = now - last
    # The time to cover shrinks while waiting: solve for the instant when the
    # elapsed time reaches what is left of it, shared among the requests.
    return max(MIN_INTERVAL - elapsed, (cover - left * elapsed) / (left + 1))


def plan(
    now: datetime,
    matches: Sequence[WatchedMatch],
    history: Mapping[date, DateHistory],
    usage: UsageSnapshot,
    policy: QuotaPolicy,
) -> Plan:
    """The next action. Date requests come before the live poll."""
    playing = any(_to_watch(m) and m.kickoff <= now < _over_at(m) for m in matches)
    wakes = [_next_midnight(now)]
    wakes += [
        at
        for m in matches
        if _to_watch(m)
        for at in (m.kickoff, _over_at(m))
        if at > now
    ]

    interval = next_poll = None
    reason = WaitReason.NO_MATCHES
    poll = False
    if playing:
        live = decide(policy, usage, now, Purpose.LIVE)
        if live.allowed:
            reason = WaitReason.BETWEEN_POLLS
            cover, left = _cover(now, matches), _live_left(now, usage, policy)
            interval = max(MIN_INTERVAL, cover / left)
            delay = _poll_delay(now, cover, left, usage)
            poll = delay <= _SLACK
            next_poll = now if poll else now + delay
        else:
            reason, next_poll = _denied(live), live.retry_at
        if next_poll is not None:
            wakes.append(next_poll)

    owed = _date_requests(now, matches, history)
    if owed:
        general = decide(policy, usage, now, Purpose.GENERAL)
        for action, at in owed:
            if at <= now and general.allowed:
                return Plan(action, interval, next_poll)
            wakes.append(at)
        if not general.allowed:
            if not playing:
                reason = _denied(general)
            if general.retry_at is not None:
                wakes.append(general.retry_at)
    if poll:
        return Plan(PollLive(), interval, next_poll)
    until = min(at for at in wakes if at > now)
    return Plan(Wait(until, reason), interval, next_poll)
