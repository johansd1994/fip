"""Decides, before anything is written, what each fixture of a payload is."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Connection, text

from src.adapters.db.silver_common import known_ids
from src.adapters.db.silver_links import Discrepancy, EntityLink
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
)


@dataclass(frozen=True)
class Plan:
    accepted: tuple[NormalisedFixture, ...]
    written: tuple[NormalisedFixture, ...]  # the accepted ones that may revise
    rejected: dict[str, InvalidFixture]  # by fixture external id
    links: tuple[EntityLink, ...]
    discrepancies: tuple[Discrepancy, ...]


def plan_fixtures(
    connection: Connection, provider: str, fixtures: Sequence[NormalisedFixture]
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
    written, discrepancies = _writable(connection, provider, accepted, ids)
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
    votes = _calendar_votes(connection, provider, fixtures, leagues, teams, unlinked)
    links: dict[str, EntityLink] = {}
    blocked: dict[str, InvalidFixture] = {}
    for external, known in names.items():
        candidates: dict[int, set[str]] = {}
        for season in seasons[external]:
            candidates |= unlinked[season]
        cast = votes.get(external, [])
        method, team_id = "calendar", cast[0] if len(set(cast)) == 1 else None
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


def _calendar_votes(
    connection: Connection,
    provider: str,
    fixtures: Sequence[NormalisedFixture],
    leagues: dict[str, int],
    teams: dict[str, int],
    unlinked: dict[tuple[int, str], dict[int, set[str]]],
) -> dict[str, list[int]]:
    """By unknown external id: the team that each of its rows with a known
    opponent points at."""
    votes: dict[str, list[int]] = {}
    pairs: dict[tuple[int, str], dict[tuple[int, int], list[FixtureCandidate]]] = {}
    for f in fixtures:
        league_id = leagues.get(f.league.external_id)
        home = teams.get(f.home.external_id)
        away = teams.get(f.away.external_id)
        if league_id is None or (home is None) == (away is None):
            continue
        season = (league_id, f.season_label)
        if season not in pairs:
            pairs[season] = _candidates(connection, provider, *season)
        side = 0 if home is None else 1  # the unknown one, in (home, away)
        options = [
            (pair[side], c)
            for pair, found in pairs[season].items()
            if pair[1 - side] == (away if home is None else home)
            and pair[side] in unlinked[season]
            for c in found
        ]
        team_id = match_opponent(f.kickoff_at, options)
        if team_id is not None:
            unknown = (f.home, f.away)[side]
            votes.setdefault(unknown.external_id, []).append(team_id)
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


def _writable(
    connection: Connection,
    provider: str,
    fixtures: Sequence[NormalisedFixture],
    ids: dict[str, int],
) -> tuple[tuple[NormalisedFixture, ...], tuple[Discrepancy, ...]]:
    """Those that may add a revision, and what the others disagree on."""
    found = connection.execute(
        text(
            "SELECT r.fixture_id, p.provider, r.status, r.kickoff_at, r.ft_home, "
            "r.ft_away FROM silver.current_fixture_revisions r "
            "JOIN bronze.raw_payloads p USING (payload_id) "
            "WHERE r.fixture_id = ANY(:ids)"
        ),
        {"ids": list(ids.values())},
    )
    current = {
        fixture_id: Observation(source, status, kickoff, Score(home, away))
        for fixture_id, source, status, kickoff, home, away in found
    }
    written: list[NormalisedFixture] = []
    discrepancies: list[Discrepancy] = []
    for f in fixtures:
        fixture_id = ids.get(f.external_id)
        if fixture_id is None:
            written.append(f)
            continue
        stored = current[fixture_id]
        incoming = Observation(provider, f.status, f.kickoff_at, f.regulation)
        differing = differences(stored, incoming)
        if may_write(
            f.season_label, provider, f.status, (stored.provider, stored.status)
        ):
            written.append(f)
            # Replacing another source's final result is still worth knowing.
            if stored.provider == provider or not (
                {stored.status, f.status} <= FINISHED_STATUSES
            ):
                continue
            differing = [d for d in differing if d[0] == "score_90"]
        discrepancies += [(fixture_id, *difference) for difference in differing]
    return tuple(written), tuple(discrepancies)
