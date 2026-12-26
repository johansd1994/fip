"""In-memory query ports for the API tests. Invented ids and names only."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from src.application.queries.common import Scope
from src.application.queries.fixtures import (
    FixtureRecord,
    FixtureRow,
    Ref,
    Revision,
    ScorePair,
    Venue,
)
from src.application.queries.leagues import CoverageCount, LeagueRow, SeasonCoverage
from src.application.queries.teams import MatchMetrics, TeamMatches, TeamRow

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
KICKOFF = datetime(2023, 8, 12, 14, 0, tzinfo=UTC)
OBSERVED = datetime(2025, 12, 23, 9, 0, tzinfo=UTC)
LEAGUE = Ref(1, "Liga Sintética")
HOME, AWAY = Ref(10, "Club Sintético A"), Ref(11, "Club Sintético B")
SCOPE = Scope(3, 0, None, OBSERVED, ("api_football",))


def fixture(fixture_id, **changes):
    row = FixtureRow(
        fixture_id,
        KICKOFF,
        "FT",
        "Regular Season - 1",
        "regular_season",
        LEAGUE,
        "2023",
        HOME,
        AWAY,
        ScorePair(2, 1),
        OBSERVED,
    )
    return replace(row, **changes)


def record(revision=True):
    found = Revision(
        1,
        KICKOFF,
        "FT",
        "Regular Season - 1",
        "regular_season",
        Venue("Estadio Sintético", None),
        ScorePair(2, 1),
        None,
        None,
        OBSERVED,
        OBSERVED,
        "api_football",
    )
    return FixtureRecord(5, LEAGUE, "2023", HOME, AWAY, found if revision else None)


def match(fixture_id, goals, *, shots=None, xg=None, days=0):
    goals_for, goals_against = goals
    points = 3 if goals_for > goals_against else int(goals_for == goals_against)
    return MatchMetrics(
        fixture_id,
        KICKOFF + timedelta(days=days),
        1,
        "2023",
        AWAY,
        True,
        goals_for,
        goals_against,
        points,
        shots,
        xg,
        "api_football" if xg is not None else None,
    )


def league(league_id=1):
    seasons = (
        SeasonCoverage(
            "2023",
            380,
            KICKOFF,
            KICKOFF + timedelta(days=280),
            {
                "injuries": None,
                "events": CoverageCount(1, 380, OBSERVED, "api_football"),
                "statistics": None,
                "lineups": None,
                "players": None,
            },
        ),
    )
    name = f"Liga Sintética {league_id:02}"
    return LeagueRow(league_id, name, None, name.lower(), seasons)


def team(team_id, name):
    return TeamRow(team_id, name, name.lower())


def after_key(rows, key_of, after, limit):
    """Keyset over rows already sorted by key_of."""
    return [row for row in rows if after is None or key_of(row) > after][:limit]


class FakeQueries:
    """One object implements the three ports; calls records what was asked."""

    def __init__(self):
        self.leagues = [league(n) for n in (1, 2, 3)]
        # Same kickoff on purpose: the id breaks the tie.
        self.fixtures = [fixture(n) for n in (1, 2, 3)]
        self.records = {5: record()}
        self.teams = [team(10, "Club Sintético A"), team(11, "Club Sintético B")]
        self.matches = {
            10: [
                match(1, (2, 1), shots=10.0, xg=1.5),
                match(2, (1, 1), days=7),
                match(3, (0, 2), shots=0.0, days=14),
            ],
            11: [],
        }
        self.scope = SCOPE
        self.calls = []
        self.error = None

    def _called(self, name, *args):
        if self.error:
            raise self.error
        self.calls.append((name, *args))

    def list_leagues(self, filters, after, limit):
        self._called("list_leagues", filters, after, limit)
        key = lambda row: (row.sort_key, row.id)  # noqa: E731
        return after_key(self.leagues, key, after, limit), self.scope

    def list_fixtures(self, filters, after, limit):
        self._called("list_fixtures", filters, after, limit)
        key = lambda row: (row.kickoff_at, row.id)  # noqa: E731
        return after_key(self.fixtures, key, after, limit), self.scope

    def fixture(self, fixture_id, as_of):
        self._called("fixture", fixture_id, as_of)
        found = self.records.get(fixture_id)
        if found and as_of and as_of < OBSERVED:
            return replace(found, revision=None)
        return found

    def list_teams(self, filters, after, limit):
        self._called("list_teams", filters, after, limit)
        key = lambda row: (row.sort_key, row.id)  # noqa: E731
        return after_key(self.teams, key, after, limit), self.scope

    def team_matches(self, team_id, filters):
        self._called("team_matches", team_id, filters)
        rows = self.matches.get(team_id)
        if rows is None:
            return None
        ref = Ref(team_id, "Club Sintético A")
        scope = replace(self.scope, matches=len(rows))
        return TeamMatches(ref, tuple(rows), scope, "team_match_metrics-1")
