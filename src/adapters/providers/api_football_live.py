"""A live answer to the state of each match of the allowed leagues.

The shape of the inline events is not yet confirmed against the real provider.
"""

from collections.abc import Mapping
from typing import Any

from src.adapters.providers.api_football_fields import get, positive_id, string
from src.adapters.providers.api_football_fixtures import other_league
from src.application.ports import LiveBatch, LiveReading, RejectedRow
from src.domain.fixtures import InvalidFixture, Score
from src.domain.live import LiveContent

# Far above any real minute or score; keeps values inside the database range.
_MAX = 1000
_DISMISSALS = ("red card", "second yellow card")


def _count(value: object, path: str) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= _MAX:
        raise InvalidFixture("DQ03", f"{path} is not a small whole number")
    return value


def _score(row: Mapping[str, Any]) -> Score:
    goals = row.get("goals")
    if goals is None:
        return Score()
    if not isinstance(goals, dict):
        raise InvalidFixture("DQ03", "goals is not an object")
    return Score(
        _count(goals.get("home"), "goals.home"),
        _count(goals.get("away"), "goals.away"),
    )


def _red_cards(row: Mapping[str, Any]) -> tuple[int, int] | None:
    """Without the events array nothing is known, which is not zero cards."""
    events = row.get("events")
    if events is None:
        return None
    if not isinstance(events, list):
        raise InvalidFixture("DQ03", "events is not a list")
    teams = (positive_id(row, "teams.home.id"), positive_id(row, "teams.away.id"))
    # By player, so that one dismissal reported twice counts once.
    dismissed: tuple[set[object], set[object]] = (set(), set())
    for number, event in enumerate(events):
        if not isinstance(event, dict):
            raise InvalidFixture("DQ03", "events has a row that is not an object")
        detail = event.get("detail")
        if event.get("type") != "Card" or str(detail).casefold() not in _DISMISSALS:
            continue
        team = positive_id(event, "team.id")
        if team not in teams:
            raise InvalidFixture("DQ01", "a card names a team that is not playing")
        player = event.get("player")
        who = player.get("id") if isinstance(player, dict) else None
        if not isinstance(who, int):
            who = f"event {number}"
        dismissed[teams.index(team)].add(who)
    return len(dismissed[0]), len(dismissed[1])


def _reading(row: object) -> LiveReading:
    if not isinstance(row, dict):
        raise InvalidFixture("DQ03", "row is not an object")
    positive_id(row, "league.id")
    external = str(positive_id(row, "fixture.id"))
    status = get(row, "fixture.status")
    content = LiveContent(
        status=string(row, "fixture.status.short"),
        elapsed=_count(status.get("elapsed"), "fixture.status.elapsed"),
        extra=_count(status.get("extra"), "fixture.status.extra"),
        score=_score(row),
        red_cards=_red_cards(row),
    )
    positive_id(row, "teams.home.id")
    positive_id(row, "teams.away.id")
    return LiveReading(external, content)


def parse_live(response: object) -> LiveBatch:
    if not isinstance(response, list):
        return LiveBatch((), (RejectedRow(None, "DQ03", "invalid payload envelope"),))
    readings: dict[str, LiveReading] = {}
    rejected: list[RejectedRow] = []
    for index, row in enumerate(response):
        if other_league(row):
            continue
        try:
            reading = _reading(row)
            if reading.external_id in readings:
                raise InvalidFixture("DQ01", "repeated fixture id")
        except InvalidFixture as error:
            rejected.append(RejectedRow(index, error.rule_id, error.reason))
            continue
        readings[reading.external_id] = reading
    return LiveBatch(tuple(readings.values()), tuple(rejected))
