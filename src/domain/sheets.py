"""Team sheets of one provider, and what contradicts the stored match."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from src.domain.fixtures import FINISHED_STATUSES, InvalidFixture

# What the source gathers in one pass: without it, their zeros say nothing.
_COLLECTED_TOGETHER = frozenset(
    (
        "shots.total",
        "shots.on",
        "fouls.committed",
        "fouls.drawn",
        "passes.key",
        "offsides",
        "goals.saves",
    )
)
# A team that played took a shot or was part of a foul.
_EVIDENCE = ("shots.total", "fouls.committed", "fouls.drawn")


@dataclass(frozen=True)
class SheetPlayer:
    external_id: str
    team_external_id: str
    name: str
    is_starter: bool
    position: str | None
    shirt_number: int | None
    formation: str | None
    appeared: bool
    stats: Mapping[str, int]  # by code; an unknown value has no entry


@dataclass(frozen=True)
class SourceSheet:
    external_id: str
    home: str  # team ids of the source
    away: str
    score: tuple[int, int]  # on the pitch, extra time included
    players: tuple[SheetPlayer, ...]


@dataclass(frozen=True)
class StoredMatch:
    status: str
    ft_home: int | None
    ft_away: int | None
    et_home: int | None  # goals of the extra time
    et_away: int | None


def check_sheet(sheet: SourceSheet, stored: StoredMatch) -> None:
    """InvalidFixture with a named rule when the sheet cannot be of this match."""
    if stored.status not in FINISHED_STATUSES:
        raise InvalidFixture("DQ_UNPLAYED", "the stored match is not finished")
    sides = {sheet.home, sheet.away}
    if {p.team_external_id for p in sheet.players} != sides:
        raise InvalidFixture("DQ_TEAM", "rows of an unknown team or of one side only")
    teams: dict[str, str] = {}
    for player in sheet.players:
        team = teams.get(player.external_id)
        if team is not None:
            if team != player.team_external_id:
                raise InvalidFixture("DQ_BOTH_TEAMS", "a player is on both teams")
            raise InvalidFixture("DQ_DUPLICATE", "a player is listed twice")
        teams[player.external_id] = player.team_external_id
    if stored.ft_home is None or stored.ft_away is None:
        return
    expected = (
        stored.ft_home + (stored.et_home or 0),
        stored.ft_away + (stored.et_away or 0),
    )
    if sheet.score != expected:
        raise InvalidFixture("DQ_SCORE", "the score differs from the stored one")


def drop_uncollected(players: tuple[SheetPlayer, ...]) -> tuple[SheetPlayer, ...]:
    """Makes unknown the counts of a team with no shot and no foul at all."""
    seen = {
        p.team_external_id
        for p in players
        if p.appeared and any(p.stats.get(code) for code in _EVIDENCE)
    }
    return tuple(
        (
            p
            if p.team_external_id in seen
            else replace(
                p,
                stats={
                    code: value
                    for code, value in p.stats.items()
                    if code not in _COLLECTED_TOGETHER
                },
            )
        )
        for p in players
    )


def goals_agree(sheet: SourceSheet) -> bool | None:
    """Whether the players' goals give the score. None without goal data of
    both teams."""
    scored = {sheet.home: 0, sheet.away: 0}
    own = dict(scored)
    known = set()
    for player in sheet.players:
        if player.appeared and "goals.total" in player.stats:
            known.add(player.team_external_id)
            scored[player.team_external_id] += player.stats["goals.total"]
            own[player.team_external_id] += player.stats.get("goals.own", 0)
    if known != set(scored):
        return None
    given = (
        scored[sheet.home] + own[sheet.away],
        scored[sheet.away] + own[sheet.home],
    )
    return given == sheet.score
