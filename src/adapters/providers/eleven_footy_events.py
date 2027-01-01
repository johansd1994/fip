"""11footy match events: goals and sendings-off by minute, for the in-play model.

A match with anything that cannot be known is discarded with its reason.
"""

import sqlite3
from collections import Counter, defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from src.adapters.providers.eleven_footy import _database
from src.domain.in_play import MatchTimeline

# Season guard (docs/ml/04-in-play.md): 2024/25 on never leaves the file.
FIRST_SEASON, LAST_SEASON = 2010, 2023

_GOALS = ("goal", "penalty_goal", "own_goal")
_REDS = ("red_card", "second_yellow_card")
_COLUMNS = {
    "matches": (
        "match_id",
        "season_id",
        "competition_code",
        "status",
        "home_team_id",
        "away_team_id",
        "home_goals",
        "away_goals",
    ),
    "seasons": ("season_id", "season"),
    "match_events": (
        "match_id",
        "sequence",
        "period",
        "minute",
        "kind",
        "team_id",
        "player_id",
        "layer",
    ),
    "match_players": (
        "match_id",
        "team_id",
        "player_id",
        "started",
        "minute_on",
        "minute_off",
        "minutes_played",
        "sent_off",
    ),
}
# Only the asked seasons are selected, whatever the table read.
_FROM = (
    "FROM matches m JOIN seasons s USING (season_id) {join}"
    "WHERE s.season IN ({seasons}) AND m.status = 'played'"
)


class SeasonNotAllowed(Exception):
    """A season the in-play work must not read."""


@dataclass
class Timelines:
    matches: list[MatchTimeline] = field(default_factory=list)
    discarded: dict[int, str] = field(default_factory=dict)  # by match id
    ignored: Counter = field(default_factory=Counter)  # events left out, by reason


class _Unknown(Exception):
    pass


def _clamp(period: int, minute: int) -> int:
    """Added time stays inside minutes 45 and 90."""
    low, high = (1, 45) if period == 1 else (46, 90)
    return min(max(minute, low), high)


def _goals(match: sqlite3.Row, events: list) -> list[tuple[int, int]]:
    sides = {match["home_team_id"]: 0, match["away_team_id"]: 1}
    found = []
    for e in events:
        # The play-by-play layer repeats the goals of the summary.
        if e["kind"] not in _GOALS or e["layer"] != "summary":
            continue
        period, minute, team = e["period"], e["minute"], e["team_id"]
        if period not in (1, 2) or minute is None or team not in sides:
            raise _Unknown("goal_unusable")
        # The team of an own goal is the one that conceded it.
        side = sides[team] ^ (e["kind"] == "own_goal")
        found.append((_clamp(period, minute), side))
    score = [sum(side == s for _, side in found) for s in (0, 1)]
    if score != [match["home_goals"], match["away_goals"]]:
        raise _Unknown("goals_do_not_add_up")
    return sorted(found)


def _on_pitch(row: sqlite3.Row, minute: int) -> bool:
    if row["started"] != 1 and row["minute_on"] is None:
        if row["minutes_played"]:
            raise _Unknown("sheet_contradiction")
        return False  # bench: the side keeps its players
    came = row["minute_on"] is None or row["minute_on"] <= minute + 1
    # The source often ends a sent-off player one minute before the card.
    return came and (row["minute_off"] is None or row["minute_off"] >= minute - 1)


def _sendings_off(
    match: sqlite3.Row, events: list, sheet: dict, ignored: Counter
) -> list[tuple[int, int]]:
    sides = {match["home_team_id"]: 0, match["away_team_id"]: 1}
    reds = [e for e in events if e["kind"] in _REDS]
    if any(e["minute"] is None or e["period"] not in (1, 2) for e in reds):
        raise _Unknown("sending_off_unknown_minute")
    # Once per player; the summary minute wins over the play-by-play one.
    reds.sort(key=lambda e: (e["layer"] != "summary", e["sequence"]))
    known: dict[int, tuple[int, int]] = {}  # player: minute, team
    unnamed = []
    for e in reds:
        minute = _clamp(e["period"], e["minute"])
        if e["player_id"] in sheet:
            team = sheet[e["player_id"]]["team_id"]
            known.setdefault(e["player_id"], (minute, team))
        else:
            unnamed.append((minute, e["team_id"]))
    for minute, team in unnamed:
        # Without a player it counts only as the repetition of a named one.
        if not any(
            abs(minute - at) <= 1 and team in (None, other)
            for at, other in known.values()
        ):
            raise _Unknown("sending_off_unknown_player")
    # Flagged on the sheet without an event: its minute is unknown.
    for player, row in sheet.items():
        if row["sent_off"] == 1 and player not in known:
            if row["started"] == 1 or row["minute_on"] is not None:
                raise _Unknown("sending_off_without_event")
    found = []
    for player, (minute, team) in known.items():
        if team not in sides:
            raise _Unknown("sending_off_unknown_player")
        if _on_pitch(sheet[player], minute):
            found.append((minute, sides[team]))
        else:
            ignored["sending_off_off_pitch"] += 1
    return sorted(found)


def read_timelines(path: Path, seasons: Collection[int]) -> Timelines:
    """The played matches of these seasons; no other season is selected."""
    wanted = sorted(seasons)
    if not wanted or wanted[0] < FIRST_SEASON or wanted[-1] > LAST_SEASON:
        raise SeasonNotAllowed(wanted)
    marks = ", ".join("?" * len(wanted))
    matches_from = _FROM.format(join="", seasons=marks)
    events_from = _FROM.format(
        join="JOIN match_events e USING (match_id) ", seasons=marks
    )
    sheets_from = _FROM.format(
        join="JOIN match_players p USING (match_id) ", seasons=marks
    )
    kinds = (*_GOALS, *_REDS)
    events: defaultdict[int, list] = defaultdict(list)
    sheets: defaultdict[int, dict] = defaultdict(dict)
    with _database(path, _COLUMNS) as database:
        matches = database.execute(
            f"SELECT m.*, s.season {matches_from} ORDER BY m.match_id", wanted
        ).fetchall()
        for row in database.execute(
            f"SELECT e.* {events_from} AND e.kind IN ({', '.join('?' * len(kinds))}) "
            "ORDER BY e.match_id, e.sequence",
            (*wanted, *kinds),
        ):
            events[row["match_id"]].append(row)
        for row in database.execute(f"SELECT p.* {sheets_from}", wanted):
            sheets[row["match_id"]][row["player_id"]] = row
    found = Timelines()
    for match in matches:
        match_id = match["match_id"]
        ignored: Counter = Counter()
        try:
            if match["home_goals"] is None or match["away_goals"] is None:
                raise _Unknown("no_score")
            goals = _goals(match, events[match_id])
            reds = _sendings_off(match, events[match_id], sheets[match_id], ignored)
        except _Unknown as unknown:
            found.discarded[match_id] = str(unknown)
            continue
        found.ignored += ignored
        found.matches.append(
            MatchTimeline(
                match_id,
                match["season"],
                match["competition_code"],
                match["home_team_id"],
                match["away_team_id"],
                tuple(goals),
                tuple(reds),
            )
        )
    return found
