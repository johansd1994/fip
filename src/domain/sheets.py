"""Team sheets of one provider: what contradicts the stored match, and linking
a source that shares no player id with the others."""

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace

from src.domain.fixtures import FINISHED_STATUSES, InvalidFixture
from src.domain.player_links import Name, name_words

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
    """Makes unknown the zeros of a team that the match itself denies."""
    totals: dict[str, Counter] = defaultdict(Counter)  # by team
    for player in players:
        if player.appeared:
            totals[player.team_external_id].update(player.stats)
    unknown = {team: _uncollected(team, totals) for team in list(totals)}
    return tuple(
        replace(
            p,
            stats={
                code: value
                for code, value in p.stats.items()
                if code not in unknown.get(p.team_external_id, _COLLECTED_TOGETHER)
            },
        )
        for p in players
    )


def _uncollected(team: str, totals: Mapping[str, Counter]) -> frozenset[str]:
    own = totals[team]
    rival = sum((c for t, c in totals.items() if t != team), Counter())
    codes: set[str] = set()
    if not any(own[code] for code in _EVIDENCE):
        codes |= _COLLECTED_TOGETHER
    # A shot on target that was no goal was saved.
    if not own["goals.saves"] and rival["shots.on"] > rival["goals.total"]:
        codes.add("goals.saves")
    if not own["goals.conceded"] and rival["goals.total"] + own["goals.own"]:
        codes.add("goals.conceded")
    return frozenset(codes)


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


def link_by_name(
    unknown: Mapping[str, tuple[str, Collection[int]]],
    squads: Mapping[int, Mapping[int, str]],
    taken: Collection[int],
    earlier: Mapping[int, Mapping[int, str]],
) -> tuple[dict[str, int], dict[str, tuple[int, ...]]]:
    """Full name within the same team, one to one.

    unknown: source id to (name, our team ids). squads: team to {player id: name}.
    taken: players this source already names. earlier: squads of other seasons,
    which never link. Returns the links and, for the rest, the namesakes that
    cast a doubt.
    """
    matches = _namesakes(unknown, squads)
    past = _namesakes(unknown, earlier)
    claims = Counter(i for found in matches.values() for i in found)
    linked = {
        key: found[0]
        for key, found in matches.items()
        if len(found) == 1 and claims[found[0]] == 1 and found[0] not in taken
    }
    doubtful = {
        k: tuple(sorted({*v, *past[k]}))
        for k, v in matches.items()
        if k not in linked and (v or past[k])
    }
    return linked, doubtful


def _namesakes(
    unknown: Mapping[str, tuple[str, Collection[int]]],
    squads: Mapping[int, Mapping[int, str]],
) -> dict[str, tuple[int, ...]]:
    named: dict[tuple[int, Name], set[int]] = defaultdict(set)
    for team, players in squads.items():
        for player_id, name in players.items():
            named[team, name_words(name)].add(player_id)
    return {
        key: tuple(sorted({i for t in teams for i in named.get((t, words), ())}))
        for key, (name, teams) in unknown.items()
        for words in [name_words(name)]
    }
