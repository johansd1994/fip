"""Stored API-Football injuries and match detail to typed rows."""

import math
import re
from collections.abc import Callable, Hashable, Iterator, Mapping
from decimal import Decimal
from typing import Any

from src.adapters.providers.api_football import (
    EVENTS_ENDPOINT,
    INJURIES_ENDPOINT,
    LINEUPS_ENDPOINT,
    PLAYERS_ENDPOINT,
    STATISTICS_ENDPOINT,
)
from src.adapters.providers.api_football_fields import (
    get,
    is_int,
    optional_string,
    positive_id,
    string,
)
from src.application.ports import RejectedRow, RowWarning, SnapshotBatch
from src.domain.fixtures import InvalidFixture
from src.domain.match_detail import (
    EventRow,
    InjuryRow,
    LineupRow,
    MatchRow,
    PlayerRef,
    PlayerStatRow,
    RelatedRole,
    SnapshotKind,
    TeamStatRow,
)

_EVENT_TYPES = frozenset({"card", "goal", "subst", "var"})
_TEAM_STATS = {
    "ball_possession": "percent",
    "passes_pct": "percent",
    "expected_goals": "goals",
} | dict.fromkeys(
    (
        "blocked_shots",
        "corner_kicks",
        "fouls",
        "goalkeeper_saves",
        "offsides",
        "passes_accurate",
        "red_cards",
        "shots_insidebox",
        "shots_off_goal",
        "shots_on_goal",
        "shots_outsidebox",
        "total_shots",
        "total_passes",
        "yellow_cards",
    ),
    "count",
)
# Both teams carry the same value, so it is wrong for at least one of them.
_UNPUBLISHED_STATS = frozenset({"goals_prevented"})
_PLAYER_STATS = {
    "games.minutes": "minutes",
    "games.rating": "rating",
    "games.captain": "flag",
    "games.substitute": "flag",
} | dict.fromkeys(
    (
        "cards.red",
        "cards.yellow",
        "dribbles.attempts",
        "dribbles.past",
        "dribbles.success",
        "duels.total",
        "duels.won",
        "fouls.committed",
        "fouls.drawn",
        "goals.assists",
        "goals.conceded",
        "goals.saves",
        "goals.total",
        "offsides",
        "passes.accurate",
        "passes.key",
        "passes.total",
        "penalty.committed",
        "penalty.missed",
        "penalty.saved",
        "penalty.scored",
        "penalty.won",
        "shots.on",
        "shots.total",
        "tackles.blocks",
        "tackles.interceptions",
        "tackles.total",
    ),
    "count",
)
# Despite its name, "accuracy" is the number of accurate passes.
_RENAMED = {
    "passes.accuracy": "passes.accurate",
    "penalty.commited": "penalty.committed",
}
# Held by lineups, and not measurements.
_NOT_STATS = frozenset({"games.number", "games.position"})

_NUMBER = re.compile(r"-?[0-9]{1,9}(\.[0-9]{1,6})?")
_MAX_NUMBER = 10**9

# A candidate row: what makes it unique (or None) and the row itself.
Candidate = Callable[[int], tuple[Hashable, MatchRow, bool]]


def _fail(rule_id: str, reason: str) -> Candidate:
    def candidate(row_no: int) -> tuple[Hashable, MatchRow, bool]:
        raise InvalidFixture(rule_id, reason)

    return candidate


def _object(value: object, path: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise InvalidFixture("DQ03", f"{path} is not an object")
    return value


def _list(source: Mapping[str, Any], key: str) -> list[Any]:
    value = source.get(key)
    if not isinstance(value, list):
        raise InvalidFixture("DQ03", f"{key} is not a list")
    return value


def _team_id(row: Mapping[str, Any]) -> str:
    return str(positive_id(row, "team.id"))


def _player(row: Mapping[str, Any]) -> PlayerRef:
    return PlayerRef(str(positive_id(row, "player.id")), string(row, "player.name"))


def _optional_player(row: Mapping[str, Any], key: str) -> PlayerRef | None:
    """None when the source gives no id: there is nobody to map."""
    person = row.get(key)
    if person is None or _object(person, key).get("id") is None:
        return None
    return PlayerRef(str(positive_id(row, f"{key}.id")), string(row, f"{key}.name"))


def _count(value: object, path: str) -> int | None:
    if value is None:
        return None
    if not is_int(value) or value > _MAX_NUMBER:
        raise InvalidFixture("DQ03", f"{path} is not an integer")
    if value < 0:
        raise InvalidFixture("DQ02", f"{path} is negative")
    return value


def _value(raw: object, unit: str | None, path: str) -> tuple[Decimal | None, str]:
    """A stat as an exact number and its unit. unit is None for unknown codes.

    An unknown code is never rejected: a value that cannot be stored is null.
    """
    if unit is not None:
        return _read(raw, unit, path)
    percent = isinstance(raw, str) and raw.endswith("%")
    guess = "percent" if percent else "flag" if isinstance(raw, bool) else "unknown"
    try:
        return _read(raw, guess, path)
    except InvalidFixture:
        return None, "unknown"


def _read(raw: object, unit: str, path: str) -> tuple[Decimal | None, str]:
    percent = isinstance(raw, str) and raw.endswith("%")
    if raw is None:
        return None, unit
    unreadable = InvalidFixture("DQ03", f"{path} is not a readable {unit}")
    if unit == "flag":
        if not isinstance(raw, bool):
            raise unreadable
        return Decimal(int(raw)), unit
    if isinstance(raw, str):
        text = raw.removesuffix("%")
        if percent != (unit == "percent") or not _NUMBER.fullmatch(text):
            raise unreadable
        number = Decimal(text)
    elif is_int(raw) or (isinstance(raw, float) and math.isfinite(raw)):
        number = Decimal(str(raw))
    else:
        raise unreadable
    if abs(number) > _MAX_NUMBER:
        raise unreadable
    if number < 0 or (unit == "percent" and number > 100):
        raise InvalidFixture("DQ02", f"{path} is out of range")
    return number, unit


class _SnapshotParser:
    """Flattens a payload into candidate rows and validates them one by one."""

    kind: SnapshotKind
    endpoint: str
    version: str
    may_be_empty = False
    rules: tuple[tuple[str, str], ...] = (
        ("DQ01", "critical"),
        ("DQ02", "critical"),
        ("DQ03", "critical"),
        ("DQ_CODE", "warning"),  # unknown stat code or event type
    )

    def parse(
        self, response: object, params: Mapping[str, Any], results: int
    ) -> SnapshotBatch:
        if not (
            isinstance(response, list)
            and (response or self.may_be_empty)
            and len(response) == results
        ):
            rejected = RejectedRow(None, "DQ03", "invalid payload envelope")
            return SnapshotBatch(self.kind, (), (rejected,), (), 1)
        rows: list[MatchRow] = []
        rejected_rows: list[RejectedRow] = []
        warnings: list[RowWarning] = []
        seen: set[Hashable] = set()
        row_no = -1
        for row_no, candidate in enumerate(self._candidates(response, params)):
            try:
                key, row, unknown_code = candidate(row_no)
                if key is not None and key in seen:
                    raise InvalidFixture("DQ01", "repeated row")
            except InvalidFixture as error:
                rejected_rows.append(RejectedRow(row_no, error.rule_id, error.reason))
                continue
            seen.add(key)
            rows.append(row)
            if unknown_code:
                warnings.append(RowWarning(row_no, "DQ_CODE"))
        return SnapshotBatch(
            self.kind,
            tuple(rows),
            tuple(rejected_rows),
            tuple(warnings),
            row_no + 1,
        )

    def _candidates(
        self, response: list[Any], params: Mapping[str, Any]
    ) -> Iterator[Candidate]:
        raise NotImplementedError


class _TeamEntryParser(_SnapshotParser):
    """Payloads with one entry per team."""

    def _candidates(
        self, response: list[Any], params: Mapping[str, Any]
    ) -> Iterator[Candidate]:
        for entry in response:
            try:
                team = _object(entry, "row")
                team_id = _team_id(team)
                rows = list(self._team_rows(team, team_id))
                # An empty picture must not replace an earlier good one.
                if not rows:
                    raise InvalidFixture("DQ03", "team entry has no rows")
                yield from rows
            except InvalidFixture as error:
                yield _fail(error.rule_id, error.reason)

    def _team_rows(self, entry: Mapping[str, Any], team_id: str) -> Iterator[Candidate]:
        raise NotImplementedError


class ApiFootballInjuryParser(_SnapshotParser):
    kind = SnapshotKind.INJURIES
    endpoint = INJURIES_ENDPOINT
    version = "api_football-injuries-1"

    def _candidates(
        self, response: list[Any], params: Mapping[str, Any]
    ) -> Iterator[Candidate]:
        for entry in response:
            yield self._row(entry, params)

    def _row(self, entry: object, params: Mapping[str, Any]) -> Candidate:
        def candidate(row_no: int) -> tuple[Hashable, MatchRow, bool]:
            row = _object(entry, "row")
            league = (
                positive_id(row, "league.id"),
                positive_id(row, "league.season"),
            )
            if league != (params.get("league"), params.get("season")):
                raise InvalidFixture(
                    "DQ01", "league or season differs from the request"
                )
            injury = InjuryRow(
                row_no,
                _team_id(row),
                str(positive_id(row, "fixture.id")),
                _player(row),
                string(row, "player.type"),
                string(row, "player.reason"),
            )
            return None, injury, False

        return candidate


class ApiFootballEventParser(_SnapshotParser):
    kind = SnapshotKind.EVENTS
    endpoint = EVENTS_ENDPOINT
    version = "api_football-events-1"
    may_be_empty = True

    def _candidates(
        self, response: list[Any], params: Mapping[str, Any]
    ) -> Iterator[Candidate]:
        for entry in response:
            yield self._row(entry)

    def _row(self, entry: object) -> Candidate:
        def candidate(row_no: int) -> tuple[Hashable, MatchRow, bool]:
            row = _object(entry, "row")
            event_type = string(row, "type")
            related = _optional_player(row, "assist")
            role = None
            if related:
                substitution = event_type.casefold() == "subst"
                role = RelatedRole.PLAYER_IN if substitution else RelatedRole.ASSIST
            get(row, "time.elapsed")
            time = row["time"]
            elapsed = _count(time["elapsed"], "time.elapsed")
            assert elapsed is not None  # get() rejected a null
            event = EventRow(
                row_no,
                _team_id(row),
                _optional_player(row, "player"),
                related,
                role,
                event_type,
                string(row, "detail"),
                optional_string(row, "comments", "comments"),
                elapsed,
                _count(time.get("extra"), "time.extra"),
            )
            return None, event, event_type.casefold() not in _EVENT_TYPES

        return candidate


class ApiFootballStatisticsParser(_TeamEntryParser):
    kind = SnapshotKind.STATISTICS
    endpoint = STATISTICS_ENDPOINT
    version = "api_football-statistics-1"

    def _team_rows(self, entry: Mapping[str, Any], team_id: str) -> Iterator[Candidate]:
        for item in _list(entry, "statistics"):
            name = item.get("type") if isinstance(item, dict) else None
            if not isinstance(name, str) or not 0 < len(name) <= 100:
                yield _fail("DQ03", "statistics.type is not a name")
                continue
            code = re.sub(r"[^a-z0-9]+", "_", name.casefold().replace("%", " pct"))
            code = code.strip("_")
            if code not in _UNPUBLISHED_STATS:
                yield self._row(team_id, code, item.get("value"))

    def _row(self, team_id: str, code: str, raw: object) -> Candidate:
        def candidate(row_no: int) -> tuple[Hashable, MatchRow, bool]:
            value, unit = _value(raw, _TEAM_STATS.get(code), f"statistics {code}")
            row = TeamStatRow(row_no, team_id, code, value, unit)
            return (team_id, code), row, code not in _TEAM_STATS

        return candidate


class ApiFootballLineupParser(_TeamEntryParser):
    kind = SnapshotKind.LINEUPS
    endpoint = LINEUPS_ENDPOINT
    version = "api_football-lineups-1"

    def _team_rows(self, entry: Mapping[str, Any], team_id: str) -> Iterator[Candidate]:
        formation = optional_string(entry, "formation", "formation")
        for key, is_starter in (("startXI", True), ("substitutes", False)):
            for item in _list(entry, key):
                yield self._row(team_id, formation, is_starter, item)

    def _row(
        self, team_id: str, formation: str | None, is_starter: bool, item: object
    ) -> Candidate:
        def candidate(row_no: int) -> tuple[Hashable, MatchRow, bool]:
            row = _object(item, "lineup entry")
            player = _player(row)
            details = row["player"]
            lineup = LineupRow(
                row_no,
                team_id,
                player,
                is_starter,
                optional_string(details, "pos", "player.pos"),
                _count(details.get("number"), "player.number"),
                optional_string(details, "grid", "player.grid"),
                formation,
            )
            return player.external_id, lineup, False

        return candidate


class ApiFootballPlayerParser(_TeamEntryParser):
    kind = SnapshotKind.PLAYERS
    endpoint = PLAYERS_ENDPOINT
    version = "api_football-players-1"

    def _team_rows(self, entry: Mapping[str, Any], team_id: str) -> Iterator[Candidate]:
        for item in _list(entry, "players"):
            try:
                row = _object(item, "player entry")
                player = _player(row)
                statistics = _list(row, "statistics")
                if len(statistics) != 1:
                    raise InvalidFixture("DQ03", "statistics is not a single block")
                block = _object(statistics[0], "statistics")
            except InvalidFixture as error:
                yield _fail(error.rule_id, error.reason)
                continue
            for group, values in block.items():
                pairs = (
                    [(f"{group}.{key}", value) for key, value in values.items()]
                    if isinstance(values, dict)
                    else [(group, values)]
                )
                for code, raw in pairs:
                    if code not in _NOT_STATS:
                        code = _RENAMED.get(code, code)
                        yield self._row(team_id, player, code, raw)

    def _row(
        self, team_id: str, player: PlayerRef, code: str, raw: object
    ) -> Candidate:
        def candidate(row_no: int) -> tuple[Hashable, MatchRow, bool]:
            if len(code) > 100:
                raise InvalidFixture("DQ03", "statistic name is too long")
            value, unit = _value(raw, _PLAYER_STATS.get(code), f"statistics {code}")
            row = PlayerStatRow(row_no, team_id, player, code, value, unit)
            return (player.external_id, code), row, code not in _PLAYER_STATS

        return candidate


DETAIL_PARSERS = (
    ApiFootballEventParser(),
    ApiFootballStatisticsParser(),
    ApiFootballLineupParser(),
    ApiFootballPlayerParser(),
)
