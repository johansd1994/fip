"""Decides, before anything is written, what each fixture of a payload is."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, TypeVar

from sqlalchemy import Connection, text

from src.adapters.db.silver_common import known_ids
from src.adapters.db.silver_links import Discrepancy, EntityLink
from src.application.ports import StoredPayload
from src.domain.fixtures import (
    FINISHED_STATUSES,
    InvalidFixture,
    NormalisedFixture,
    Score,
    Stage,
    normalise_name,
)
from src.domain.matching import (
    FixtureCandidate,
    match_fixture,
    match_opponent,
    match_team,
)
from src.domain.providers import (
    Observation,
    differences,
    is_primary,
    may_create,
    may_write,
    priority_rank,
)

Seen = TypeVar("Seen", bound="Judged")


class Judged(Protocol):
    """What the write rules need to know of an incoming match."""

    @property
    def external_id(self) -> str: ...
    @property
    def season_label(self) -> str: ...
    @property
    def status(self) -> str: ...
    @property
    def kickoff_at(self) -> datetime: ...
    @property
    def regulation(self) -> Score: ...


@dataclass(frozen=True)
class Plan:
    accepted: tuple[NormalisedFixture, ...]
    written: tuple[NormalisedFixture, ...]  # the accepted ones that may revise
    rejected: dict[str, InvalidFixture]  # by fixture external id
    links: tuple[EntityLink, ...]
    discrepancies: tuple[Discrepancy, ...]


def plan_fixtures(
    connection: Connection,
    provider: str,
    fixtures: Sequence[NormalisedFixture],
    payload: StoredPayload,
) -> Plan:
    rejected: dict[str, InvalidFixture] = {}
    leagues = known_ids(
        connection, "league", provider, [f.league.external_id for f in fixtures]
    )
    # Only API-Football may bring a competition nobody had.
    if not is_primary(provider):
        for f in fixtures:
            if f.league.external_id not in leagues:
                rejected[f.external_id] = InvalidFixture(
                    "DQ_LEAGUE", "league is not linked"
                )
    teams, team_links = _teams(connection, provider, fixtures, leagues, rejected)
    ids, fixture_links = _fixtures(
        connection, provider, fixtures, leagues, teams, rejected
    )
    accepted = tuple(f for f in fixtures if f.external_id not in rejected)
    written, discrepancies = writable(connection, provider, payload, accepted, ids)
    used = {t.external_id for f in accepted for t in (f.home, f.away)}
    links = [link for link in team_links if link.external_id in used]
    links += [link for link in fixture_links if link.external_id not in rejected]
    return Plan(accepted, written, rejected, tuple(links), discrepancies)


def _teams(
    connection: Connection,
    provider: str,
    fixtures: Sequence[NormalisedFixture],
    leagues: dict[str, int],
    rejected: dict[str, InvalidFixture],
) -> tuple[dict[str, int], list[EntityLink]]:
    """Team ids by external id, known or to be linked, and those links.

    An unknown team is one of the same league season that another source
    created when the calendar shows it. Without that, API-Football takes the
    one with its name, and a lower provider waits rather than make a namesake
    twin. A team absent from the result is a new one.
    """
    externals = [t.external_id for f in fixtures for t in (f.home, f.away)]
    teams = known_ids(connection, "team", provider, externals)
    names: dict[str, set[str]] = {}
    seasons: dict[str, set[tuple[int, str]]] = {}
    for f in fixtures:
        league_id = leagues.get(f.league.external_id)
        for team in (f.home, f.away):
            if (
                team.external_id not in teams
                and league_id is not None
                and f.external_id not in rejected
            ):
                names.setdefault(team.external_id, set()).add(normalise_name(team.name))
                seasons.setdefault(team.external_id, set()).add(
                    (league_id, f.season_label)
                )
    unlinked = {
        season: _unlinked_teams(connection, provider, *season)
        for season in set().union(*seasons.values())
    }
    votes, banned, voted = _settled_votes(
        connection, provider, fixtures, leagues, teams, unlinked
    )
    links: dict[str, EntityLink] = {}
    blocked: dict[str, InvalidFixture] = {}
    for external, known in names.items():
        candidates: dict[int, set[str]] = {}
        for season in seasons[external]:
            candidates |= unlinked[season]
        cast = votes.get(external, [])
        method, team_id = "calendar", cast[0] if len(set(cast)) == 1 else None
        if external in banned and len(set(cast)) == 1:
            blocked[external] = InvalidFixture(
                "DQ_TEAM_MATCH", "two teams match one known team"
            )
            continue
        if team_id is None:
            method = "name_in_season"
            if is_primary(provider):
                try:
                    team_id = match_team(known, candidates)
                except InvalidFixture as error:
                    blocked[external] = error
            elif any(not known.isdisjoint(n) for n in candidates.values()):
                blocked[external] = InvalidFixture(
                    "DQ_TEAM_MATCH", "the calendar does not confirm the namesake"
                )
            elif external in voted:
                blocked[external] = InvalidFixture(
                    "DQ_TEAM_MATCH", "the calendar rows disagree"
                )
        if team_id is not None:
            league_id, label = min(seasons[external])
            evidence = {
                "league_id": league_id,
                "season": label,
                "candidates": len(candidates),
                "votes": len(cast),
            }
            links[external] = EntityLink("team", external, team_id, method, evidence)
    claims = Counter(link.entity_id for link in links.values())
    for external, link in list(links.items()):
        if claims[link.entity_id] > 1:
            del links[external]
            blocked[external] = InvalidFixture(
                "DQ_TEAM_MATCH", "two teams match one known team"
            )
    for f in fixtures:
        for team in (f.home, f.away):
            if team.external_id in blocked:
                rejected.setdefault(f.external_id, blocked[team.external_id])
    teams |= {external: link.entity_id for external, link in links.items()}
    return teams, list(links.values())


def _settled_votes(
    connection: Connection,
    provider: str,
    fixtures: Sequence[NormalisedFixture],
    leagues: dict[str, int],
    teams: dict[str, int],
    unlinked: dict[tuple[int, str], dict[int, set[str]]],
) -> tuple[dict[str, list[int]], set[str], set[str]]:
    """Votes once the teams they name have voted for their opponents in turn,
    the teams that can no longer be linked by them (split, or two on one), and
    all that had a vote at some point, even through a team refused later.
    """
    pairs = {season: _candidates(connection, provider, *season) for season in unlinked}
    named: dict[str, int] = {}
    banned: set[str] = set()
    voted: set[str] = set()
    while True:
        votes = _calendar_votes(fixtures, leagues, teams, named, unlinked, pairs)
        agreed = {e: cast[0] for e, cast in votes.items() if len(set(cast)) == 1}
        claims = Counter(agreed.values())
        refused = set(votes) - set(agreed)
        refused |= {e for e, team_id in agreed.items() if claims[team_id] > 1}
        voted |= set(votes)
        if not refused <= banned:
            # What a refused team named is no longer known: start over without it.
            named, banned = {}, banned | refused
            continue
        found = {e: t for e, t in agreed.items() if e not in banned}
        # Ends: between bans, which are for good, names are only added.
        if found == named:
            return votes, banned, voted
        named = found


def _calendar_votes(
    fixtures: Sequence[NormalisedFixture],
    leagues: dict[str, int],
    teams: dict[str, int],
    named: dict[str, int],
    unlinked: dict[tuple[int, str], dict[int, set[str]]],
    pairs: dict[tuple[int, str], dict[tuple[int, int], list[FixtureCandidate]]],
) -> dict[str, list[int]]:
    """By unknown external id: the team that each of its rows with a known or
    already named opponent points at."""
    votes: dict[str, list[int]] = {}
    known = teams | named
    for f in fixtures:
        league_id = leagues.get(f.league.external_id)
        if league_id is None:
            continue
        season = (league_id, f.season_label)
        sides = (f.home, f.away)
        for side, team in enumerate(sides):
            opponent = known.get(sides[1 - side].external_id)
            if team.external_id in teams or opponent is None:
                continue
            options = [
                (pair[side], c)
                for pair, found in pairs.get(season, {}).items()
                if pair[1 - side] == opponent and pair[side] in unlinked[season]
                for c in found
            ]
            team_id = match_opponent(f.kickoff_at, options)
            if team_id is not None:
                votes.setdefault(team.external_id, []).append(team_id)
    return votes


def _unlinked_teams(
    connection: Connection, provider: str, league_id: int, label: str
) -> dict[int, set[str]]:
    """Teams of a league season without an id of this provider, by their names."""
    found = connection.execute(
        text(
            "SELECT n.team_id, n.normalized_name FROM silver.seasons s "
            "JOIN silver.fixtures f USING (season_id) "
            "JOIN silver.team_names n "
            "ON n.team_id IN (f.home_team_id, f.away_team_id) "
            "WHERE s.league_id = :league AND s.label = :label "
            "AND NOT EXISTS (SELECT 1 FROM silver.team_external_ids x "
            "WHERE x.team_id = n.team_id AND x.provider = :provider)"
        ),
        {"league": league_id, "label": label, "provider": provider},
    )
    teams: dict[int, set[str]] = {}
    for team_id, name in found:
        teams.setdefault(team_id, set()).add(name)
    return teams


def _candidates(
    connection: Connection, provider: str, league_id: int, label: str
) -> dict[tuple[int, int], list[FixtureCandidate]]:
    """By (home, away): the season's fixtures without an id of this provider."""
    found = connection.execute(
        text(
            "SELECT f.home_team_id, f.away_team_id, f.fixture_id, r.kickoff_at, "
            "r.stage FROM silver.seasons s "
            "JOIN silver.fixtures f USING (season_id) "
            "JOIN silver.current_fixture_revisions r USING (fixture_id) "
            "WHERE s.league_id = :league AND s.label = :label "
            "AND NOT EXISTS (SELECT 1 FROM silver.fixture_external_ids x "
            "WHERE x.fixture_id = f.fixture_id AND x.provider = :provider)"
        ),
        {"league": league_id, "label": label, "provider": provider},
    )
    pairs: dict[tuple[int, int], list[FixtureCandidate]] = {}
    for home, away, fixture_id, kickoff_at, stage in found:
        pairs.setdefault((home, away), []).append(
            FixtureCandidate(fixture_id, kickoff_at, Stage(stage))
        )
    return pairs


def _fixtures(
    connection: Connection,
    provider: str,
    fixtures: Sequence[NormalisedFixture],
    leagues: dict[str, int],
    teams: dict[str, int],
    rejected: dict[str, InvalidFixture],
) -> tuple[dict[str, int], list[EntityLink]]:
    """Existing fixture ids by external id, and the links among them."""
    ids = known_ids(connection, "fixture", provider, [f.external_id for f in fixtures])
    seasons: dict[tuple[int, str], dict] = {}
    links: dict[str, EntityLink] = {}
    for f in fixtures:
        if f.external_id in ids or f.external_id in rejected:
            continue
        home = teams.get(f.home.external_id)
        away = teams.get(f.away.external_id)
        league_id = leagues.get(f.league.external_id)
        candidates: list[FixtureCandidate] = []
        try:
            if home is not None and home == away:
                raise InvalidFixture("DQ01", "home and away are the same team")
            if home is not None and away is not None and league_id is not None:
                season = (league_id, f.season_label)
                if season not in seasons:
                    seasons[season] = _candidates(connection, provider, *season)
                candidates = seasons[season].get((home, away), [])
            match = match_fixture(f.kickoff_at, f.stage, candidates)
            if match is None and not may_create(f.season_label, provider):
                raise InvalidFixture("DQ_SEASON", "season is closed to this provider")
        except InvalidFixture as error:
            rejected[f.external_id] = error
            continue
        if match is not None:
            evidence = {"league_id": league_id, "candidates": len(candidates)}
            links[f.external_id] = EntityLink(
                "fixture", f.external_id, match, "season_and_teams", evidence
            )
    claims = Counter(link.entity_id for link in links.values())
    for external, link in list(links.items()):
        if claims[link.entity_id] > 1:
            del links[external]
            rejected[external] = InvalidFixture(
                "DQ_FIXTURE_MATCH", "two rows are the same fixture"
            )
    ids |= {external: link.entity_id for external, link in links.items()}
    return ids, list(links.values())


def _as_of(
    connection: Connection, ids: list[int], payload: StoredPayload
) -> dict[int, Observation]:
    """Each match as it stood when the payload was observed, not as it stands now,
    so that a late payload is judged like a punctual one. Its owner is the
    highest priority provider that reported that status, kickoff and score:
    a source that only confirmed them counts, and so does one whose result was
    appended again after a lower priority observation.
    """
    found = connection.execute(
        text(
            "SELECT DISTINCT ON (r.fixture_id) r.fixture_id, r.status, "
            "r.kickoff_at, r.ft_home, r.ft_away, own.provider, ARRAY("
            "SELECT p.provider FROM silver.fixture_observations o "
            "JOIN silver.fixture_revisions v USING (fixture_id, revision_no) "
            "JOIN bronze.raw_payloads p ON p.payload_id = o.payload_id "
            "WHERE o.fixture_id = r.fixture_id "
            "AND (v.status, v.kickoff_at, v.ft_home, v.ft_away) IS NOT DISTINCT "
            "FROM (r.status, r.kickoff_at, r.ft_home, r.ft_away) "
            "AND (o.observed_at, o.payload_id) <= (:observed_at, :payload_id)) "
            "FROM silver.fixture_revisions r "
            "JOIN bronze.raw_payloads own ON own.payload_id = r.payload_id "
            "WHERE r.fixture_id = ANY(:ids) "
            "AND (r.observed_at, r.payload_id) <= (:observed_at, :payload_id) "
            "ORDER BY r.fixture_id, r.observed_at DESC, r.payload_id DESC, "
            "r.revision_no DESC"
        ),
        {
            "ids": ids,
            "observed_at": payload.observed_at,
            "payload_id": payload.payload_id,
        },
    )
    return {
        fixture_id: Observation(
            min((own, *sources), key=priority_rank),
            status,
            kickoff,
            Score(home, away),
        )
        for fixture_id, status, kickoff, home, away, own, sources in found
    }


def writable(
    connection: Connection,
    provider: str,
    payload: StoredPayload,
    fixtures: Sequence[Seen],
    ids: dict[str, int],
) -> tuple[tuple[Seen, ...], tuple[Discrepancy, ...]]:
    """Those that may add a revision, and what the others disagree on."""
    current = _as_of(connection, list(ids.values()), payload)
    written: list[Seen] = []
    discrepancies: list[Discrepancy] = []
    for f in fixtures:
        fixture_id = ids.get(f.external_id)
        stored = None if fixture_id is None else current.get(fixture_id)
        if stored is None:
            # New, or older than all that is known: history that cannot be current.
            if may_create(f.season_label, provider):
                written.append(f)
            continue
        assert fixture_id is not None
        incoming = Observation(provider, f.status, f.kickoff_at, f.regulation)
        differing = differences(stored, incoming)
        if may_write(
            f.season_label, provider, f.status, (stored.provider, stored.status)
        ):
            written.append(f)
            # Replacing another source's final result is still worth knowing.
            same = priority_rank(stored.provider) == priority_rank(provider)
            if same or not ({stored.status, f.status} <= FINISHED_STATUSES):
                continue
            differing = [d for d in differing if d[0] == "score_90"]
        discrepancies += [(fixture_id, *difference) for difference in differing]
    return tuple(written), tuple(discrepancies)
