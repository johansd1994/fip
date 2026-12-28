"""A scripted, invented match day behind the real client. No network.

It answers the live and date queries the way the client expects them, as a
function of the simulated time, so that the quota, the retries, the parsers and
the storage are the real ones. Every team, league and result is invented. The
shape of the inline events is assumed, as in the live reader.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import httpx

PROVIDER_NAME = "synthetic_replay"
_TEAMS = (
    "Atlético Imaginario",
    "Deportivo Ficticio",
    "Real Inventado",
    "Unión Ensayo",
    "Sporting Maqueta",
    "Racing Simulado",
    "Club Hipótesis",
    "Ciudad Supuesta",
    "Estrella de Prueba",
    "Fénix Sintético",
    "Puerto Ejemplo",
    "Villa Borrador",
    "Norte Figurado",
    "Sur Aparente",
    "Lagos de Mentira",
    "Cumbre Teórica",
)
_TEAM_BASE = 900_000
_LIVE = frozenset({"1H", "HT", "2H", "ET", "BT", "P", "SUSP", "INT"})
_FINISHED = frozenset({"FT", "AET", "PEN"})
# A finished match stays in the live answer for a while, then vanishes.
_STAYS_AFTER_END = 15
# Minutes from the start of the replay; they apply to whatever is asked then.
_TIMEOUT = range(40, 50)
_EMPTY = range(75, 85)
_SERVER_ERROR = range(95, 105)
_RATE_LIMIT = range(130, 140)
_RETRY_AFTER = 600


@dataclass(frozen=True)
class _Match:
    number: int
    league: int
    kickoff: int = 0  # minutes after the start
    goals: tuple[tuple[int, int], ...] = ()  # (match minute, side)
    disallowed: tuple[int, int, int] | None = None  # (from, side, until)
    reds: tuple[tuple[int, int], ...] = ()  # (match minute, side)
    added: int = 3  # minutes of added time in the second half
    cup: bool = False  # extra time and penalties
    suspended_from: int | None = None
    frozen: tuple[int, int] | None = None  # the same answer is repeated
    stale: tuple[int, int, int] | None = None  # (from, to, minute shown instead)
    events: bool = True


_MATCHES = (
    _Match(1, 39, goals=((20, 0),)),
    _Match(2, 140, disallowed=(20, 0, 35)),
    _Match(3, 135, reds=((75, 1),)),
    _Match(4, 61, goals=((112, 0),), added=8),
    _Match(5, 2, goals=((30, 0), (80, 1)), cup=True),
    _Match(6, 78, goals=((10, 0),), suspended_from=30),
    _Match(7, 39, kickoff=30, frozen=(20, 32), stale=(80, 92, 70)),
    _Match(8, 140, kickoff=30, goals=((50, 1),), events=False),
)


@dataclass(frozen=True)
class _Moment:
    status: str
    elapsed: int | None = None
    extra: int | None = None


def _moment(match: _Match, minute: int) -> _Moment:
    """The state of the clock a number of minutes after the kickoff."""
    if minute < 0:
        return _Moment("NS")
    if match.suspended_from is not None and minute >= match.suspended_from:
        return _Moment("SUSP", match.suspended_from)
    second_half_ends = 110 + match.added
    if minute < 45:
        return _Moment("1H", minute)
    if minute < 50:
        return _Moment("1H", 45, minute - 45)
    if minute < 65:
        return _Moment("HT", 45)
    if minute < 110:
        return _Moment("2H", 45 + minute - 65)
    if minute < second_half_ends:
        return _Moment("2H", 90, minute - 110)
    if not match.cup:
        return _Moment("FT", 90)
    if minute < second_half_ends + 3:
        return _Moment("BT", 90)
    if minute < second_half_ends + 36:
        return _Moment("ET", 90 + min(minute - second_half_ends - 3, 30))
    if minute < second_half_ends + 51:
        return _Moment("P", 120)
    return _Moment("PEN", 120)


def _end(match: _Match) -> int:
    return 110 + match.added + (51 if match.cup else 0)


def _goals(match: _Match, minute: int) -> list[int]:
    score = [0, 0]
    for at, side in match.goals:
        score[side] += minute >= at
    if match.disallowed:
        since, side, until = match.disallowed
        score[side] += since <= minute < until
    return score


def _shown(match: _Match, minute: int) -> int:
    """The match minute the provider answers with, which may be behind."""
    if match.frozen and match.frozen[0] <= minute < match.frozen[1]:
        return match.frozen[0]
    if match.stale and match.stale[0] <= minute < match.stale[1]:
        return match.stale[2]
    return minute


def _team(number: int, side: int) -> dict[str, Any]:
    index = 2 * (number - 1) + side
    return {"id": _TEAM_BASE + index, "name": _TEAMS[index]}


def _pair(values: list[int] | tuple[int, int] | None) -> dict[str, int | None]:
    return {
        "home": None if values is None else values[0],
        "away": None if values is None else values[1],
    }


def _row(match: _Match, start: datetime, minute: int, *, live: bool) -> dict:
    moment = _moment(match, minute)
    kickoff = start + timedelta(minutes=match.kickoff)
    season = kickoff.year if kickoff.month >= 7 else kickoff.year - 1
    started = moment.status != "NS"
    done = moment.status in _FINISHED
    goals = _goals(match, minute) if started else None
    # Regulation goals only: extra time adds none in these scripts.
    row: dict[str, Any] = {
        "fixture": {
            "id": int(start.strftime("%Y%m%d")) * 100 + match.number,
            "date": kickoff.isoformat(),
            "status": {
                "short": moment.status,
                "elapsed": moment.elapsed,
                "extra": moment.extra,
            },
            "venue": {
                "id": _TEAM_BASE + match.number,
                "name": f"Estadio Ficticio {match.number}",
                "city": "Ciudad Inventada",
            },
        },
        "league": {
            "id": match.league,
            "season": season,
            "name": f"Liga Sintética {match.league}",
            "country": "Ninguno",
            "round": "Quarter-finals" if match.cup else "Regular Season - 1",
        },
        "teams": {"home": _team(match.number, 0), "away": _team(match.number, 1)},
        "goals": _pair(goals),
        "score": {
            "fulltime": _pair(goals if done else None),
            "extratime": _pair((0, 0) if done and match.cup else None),
            "penalty": _pair((4, 3) if done and match.cup else None),
        },
    }
    if live and match.events:
        row["events"] = [
            {
                "type": "Card",
                "detail": "Red Card",
                "team": {"id": _team(match.number, side)["id"]},
                "player": {"id": _TEAM_BASE + at},
            }
            for at, side in match.reds
            if minute >= at
        ]
    return row


def _live_rows(start: datetime, minute: int) -> list[dict]:
    rows = []
    for match in _MATCHES:
        played = minute - match.kickoff
        status = _moment(match, played).status
        just_ended = status in _FINISHED and played < _end(match) + _STAYS_AFTER_END
        if status in _LIVE or just_ended:
            rows.append(_row(match, start, _shown(match, played), live=True))
    return rows


def _date_rows(start: datetime, minute: int, day: date) -> list[dict]:
    return [
        _row(match, start, minute - match.kickoff, live=False)
        for match in _MATCHES
        if (start + timedelta(minutes=match.kickoff)).date() == day
    ]


def _answer(rows: list[dict]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "errors": [],
            "results": len(rows),
            "paging": {"current": 1, "total": 1},
            "response": rows,
        },
    )


def replay_transport(
    start: datetime, clock: Callable[[], datetime]
) -> httpx.BaseTransport:
    """The whole day, from start: kickoffs, incidents of the provider and results."""

    def handle(request: httpx.Request) -> httpx.Response:
        minute = int((clock() - start) / timedelta(minutes=1))
        if minute in _TIMEOUT:
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        if minute in _SERVER_ERROR:
            return httpx.Response(503)
        if minute in _RATE_LIMIT:
            return httpx.Response(429, headers={"retry-after": str(_RETRY_AFTER)})
        day = request.url.params.get("date")
        if day is not None:
            return _answer(_date_rows(start, minute, date.fromisoformat(day)))
        return _answer([] if minute in _EMPTY else _live_rows(start, minute))

    return httpx.MockTransport(handle)
