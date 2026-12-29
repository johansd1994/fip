"""Linking stored players to the players of another source.

A visible duplicate is preferable to merging two people: a player is linked only
when one candidate matches the name, one to one, and nothing contradicts it.
"""

import html
import re
from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from src.domain.fixtures import InvalidFixture, Stage, normalise_name
from src.domain.matching import FixtureCandidate, match_fixture

FULL_NAME = "full_name"
INITIAL_SURNAME = "initial_surname"

TeamSeason = tuple[int, str]  # our team id and season label
Name = tuple[str, ...]  # comparable words

# Letters that Unicode does not split into a base letter and an accent.
_LETTERS = str.maketrans(
    {
        "ø": "o",
        "ł": "l",
        "đ": "d",
        "ð": "d",
        "þ": "th",
        "æ": "ae",
        "œ": "oe",
        "ı": "i",
    }
)
_APOSTROPHES = re.compile("['’‘`´ʼ]")
_SEPARATORS = re.compile(r"[-‐‑–.]")


class Reason(StrEnum):
    """Why a stored player stays unlinked."""

    NO_TEAM_SEASON = "no_team_season"
    TEAM_NOT_LINKED = "team_not_linked"
    NO_CANDIDATE = "no_candidate"
    SEVERAL_CANDIDATES = "several_candidates"
    SHARED_CANDIDATE = "shared_candidate"
    CONTRADICTED_BY_ABSENCE = "contradicted_by_absence"
    PARTICIPATION_UNKNOWN = "participation_unknown"


@dataclass(frozen=True)
class ExistingPlayer:
    player_id: int
    names: tuple[str, ...]  # the current name first
    teams: frozenset[TeamSeason]
    absences: frozenset[int]  # fixtures reported as a certain absence


@dataclass(frozen=True)
class Candidate:
    player_id: int
    name: str
    short_name: str | None
    teams: frozenset[TeamSeason]
    played: frozenset[int]  # our fixtures
    unknown: frozenset[int]  # on the sheet, nothing says whether they played
    sheets: Mapping[str, int] = field(default_factory=dict)  # by season
    appearances: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Decision:
    player_id: int
    reason: Reason | None  # None: linked
    method: str | None = None
    candidate_id: int | None = None
    candidates: tuple[int, ...] = ()


@dataclass(frozen=True)
class SheetEntry:
    match_id: int
    season: str
    team_id: int  # of the other source
    player_id: int
    started: bool
    minute_on: int | None
    minutes: int | None


@dataclass(frozen=True)
class SourceMatch:
    """A match of the other source, with our league and team ids."""

    match_id: int
    league_id: int
    season: str
    home_id: int
    away_id: int
    kickoff_at: datetime
    stage: Stage


@dataclass(frozen=True)
class StoredFixture:
    fixture_id: int
    league_id: int
    season: str
    home_id: int
    away_id: int
    kickoff_at: datetime
    stage: Stage


def name_words(name: str) -> Name:
    """No case, accents or apostrophes; hyphens and periods separate words."""
    plain = _APOSTROPHES.sub("", html.unescape(name))
    plain = _SEPARATORS.sub(" ", plain)
    return tuple(normalise_name(plain).translate(_LETTERS).split())


def _abbreviation(words: Name) -> tuple[Name, Name]:
    """Leading initials and the surname words after them."""
    count = 0
    while count < len(words) - 1 and len(words[count]) == 1:
        count += 1
    return words[:count], words[count:]


def _fits(initials: Name, surname: Name, theirs: Name) -> bool:
    """theirs ends with the surname, and its given names start with the initials.

    Initials beyond their given names are ignored, the first one never is.
    """
    given = theirs[: -len(surname)]
    if not given or theirs[-len(surname) :] != surname:
        return False
    return all(word.startswith(i) for i, word in zip(initials, given, strict=False))


def name_method(ours: Collection[str], theirs: Collection[str | None]) -> str | None:
    """How any of our names matches any of theirs, or None."""
    others = [name_words(n) for n in theirs if n]
    method = None
    for name in ours:
        words = name_words(name)
        initials, surname = _abbreviation(words)
        if initials:
            if any(_fits(initials, surname, other) for other in others):
                method = INITIAL_SURNAME
        elif words and words in others:
            return FULL_NAME
    return method


def _resembles(ours: Collection[str], candidate: Candidate) -> bool:
    """Same initial, and the surname anywhere after it: enough to doubt."""
    for name in ours:
        initials, surname = _abbreviation(name_words(name))
        if not initials:
            continue
        for other in (candidate.name, candidate.short_name):
            words = name_words(other or "")
            if not words or not words[0].startswith(initials[0]):
                continue
            size = len(surname)
            if any(words[i : i + size] == surname for i in range(1, len(words))):
                return True
    return False


def _by_team(candidates: Sequence[Candidate]) -> dict[TeamSeason, list[Candidate]]:
    found: dict[TeamSeason, list[Candidate]] = defaultdict(list)
    for candidate in candidates:
        for team in candidate.teams:
            found[team].append(candidate)
    return found


def _named(
    player: ExistingPlayer, squads: Mapping[TeamSeason, list[Candidate]]
) -> tuple[dict[int, tuple[Candidate, str]], set[int]]:
    """Teammates whose name matches, and every teammate that casts a doubt."""
    matched: dict[int, tuple[Candidate, str]] = {}
    doubtful: set[int] = set()
    teammates = {c.player_id: c for t in player.teams for c in squads.get(t, ())}
    for candidate in teammates.values():
        method = name_method(player.names, (candidate.name, candidate.short_name))
        if method:
            matched[candidate.player_id] = candidate, method
        if method or _resembles(player.names, candidate):
            doubtful.add(candidate.player_id)
    return matched, doubtful


def _decide(
    player: ExistingPlayer,
    matched: Mapping[int, tuple[Candidate, str]],
    doubtful: set[int],
    claims: Mapping[int, int],
    linked_teams: Collection[int],
) -> Decision:
    def refused(reason: Reason) -> Decision:
        return Decision(player.player_id, reason, candidates=tuple(sorted(doubtful)))

    if not player.teams:
        return refused(Reason.NO_TEAM_SEASON)
    if not matched:
        linked = any(team in linked_teams for team, _ in player.teams)
        return refused(Reason.NO_CANDIDATE if linked else Reason.TEAM_NOT_LINKED)
    if len(doubtful) > 1:
        return refused(Reason.SEVERAL_CANDIDATES)
    [(candidate, method)] = matched.values()
    if claims[candidate.player_id] > 1:
        return refused(Reason.SHARED_CANDIDATE)
    if player.absences & candidate.played:
        return refused(Reason.CONTRADICTED_BY_ABSENCE)
    if player.absences & candidate.unknown:
        return refused(Reason.PARTICIPATION_UNKNOWN)
    return Decision(
        player.player_id, None, method, candidate.player_id, (candidate.player_id,)
    )


def link_players(
    players: Sequence[ExistingPlayer],
    candidates: Sequence[Candidate],
    linked_teams: Collection[int],
) -> list[Decision]:
    """One decision per stored player. linked_teams: ours known to the source."""
    squads = _by_team(candidates)
    named = [(p, *_named(p, squads)) for p in players]
    # The other direction: how many stored players could be each candidate.
    claims = Counter(i for _, matched, _ in named for i in matched)
    return [_decide(p, m, d, claims, linked_teams) for p, m, d in named]


def _participation(entry: SheetEntry) -> bool | None:
    """Whether they played; None when the sheet does not say."""
    if entry.started or entry.minute_on is not None or (entry.minutes or 0) > 0:
        return True
    return None if entry.minutes is None else False


def _candidate(
    player_id: int,
    name: tuple[str, str | None],
    entries: Sequence[tuple[int, SheetEntry]],
    fixtures: Mapping[int, int],
) -> Candidate:
    """entries: (our team id, sheet entry)."""
    states = {(e.match_id, _participation(e), e.season) for _, e in entries}
    played = {m for m, state, _ in states if state}
    unknown = {m for m, state, _ in states if state is None} - played
    sheets = Counter(s for _, s in {(e.match_id, e.season) for _, e in entries})
    appearances = Counter(s for m, state, s in states if state)
    return Candidate(
        player_id,
        name[0],
        name[1],
        frozenset((team, e.season) for team, e in entries),
        frozenset(fixtures[m] for m in played if m in fixtures),
        frozenset(fixtures[m] for m in unknown if m in fixtures),
        dict(sheets),
        dict(appearances),
    )


def build_candidates(
    sheets: Sequence[SheetEntry],
    names: Mapping[int, tuple[str, str | None]],
    merges: Mapping[int, int],
    teams: Mapping[str, int],
    fixtures: Mapping[int, int],
) -> list[Candidate]:
    """Players on the sheets of linked teams, under their kept ids.

    teams: source team id to ours. fixtures: source match id to our fixture.
    """
    entries: dict[int, list[tuple[int, SheetEntry]]] = defaultdict(list)
    for entry in sheets:
        team = teams.get(str(entry.team_id))
        player = merges.get(entry.player_id, entry.player_id)
        if team is not None and player in names:
            entries[player].append((team, entry))
    return [_candidate(p, names[p], found, fixtures) for p, found in entries.items()]


def pair_matches(
    source: Sequence[SourceMatch], fixtures: Sequence[StoredFixture]
) -> dict[int, int]:
    """Source match id to our fixture, only where the pairing is one to one."""
    stored: dict[tuple, list[FixtureCandidate]] = defaultdict(list)
    for f in fixtures:
        key = (f.league_id, f.season, f.home_id, f.away_id)
        stored[key].append(FixtureCandidate(f.fixture_id, f.kickoff_at, f.stage))
    pairs = {}
    for match in source:
        key = (match.league_id, match.season, match.home_id, match.away_id)
        try:
            found = match_fixture(match.kickoff_at, match.stage, stored.get(key, []))
        except InvalidFixture:
            continue
        if found is not None:
            pairs[match.match_id] = found
    taken = Counter(pairs.values())
    return {match: f for match, f in pairs.items() if taken[f] == 1}
