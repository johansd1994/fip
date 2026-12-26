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
from src.application.queries.models import MetricRow, ModelRow
from src.application.queries.predictions import PredictionLookup, StoredPrediction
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


def stored_prediction(version_id="m2-sintetico", family="m2", **changes):
    row = StoredPrediction(
        version_id=version_id,
        family=family,
        phase="pre_match",
        cutoff_at=KICKOFF - timedelta(hours=1),
        kickoff_at=KICKOFF,
        block="comparison-2023-08",
        probabilities=(0.5, 0.3, 0.2),
        expected_goals=(1.5, 1.0),
        rho=-0.05,
        matrix=((0.4, 0.2), (0.2, 0.1)),
        tail=0.1,
        feature_version="pre_match-1",
        warnings=(),
        evaluation_sha256="a" * 64,
        params_sha256="b" * 64,
        from_registered_artifact=True,
        published_at=OBSERVED,
    )
    return replace(row, **changes)


def model(version_id, family="m2", **changes):
    row = ModelRow(
        id=version_id,
        family=family,
        target="result_90",
        phase="pre_match",
        state="candidate",
        chosen_by_rule=False,
        feature_version="pre_match-1",
        evaluation_sha256="a" * 64,
        code_revision="c" * 40,
        created_at=OBSERVED,
        log_loss=(MetricRow("validation", "all", "log_loss", 0.98, 10, 0.9, 1.1),),
    )
    return replace(row, **changes)


class FakeQueries:
    """One object implements every port; calls records what was asked."""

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
        self.models = [model("m1-sintetico", "m1"), model("m2-sintetico")]
        self.metrics = [
            MetricRow("validation", "all", "log_loss", 0.98, 10, 0.9, 1.1),
            MetricRow("test", "39", "brier", None, 0, None, None),
        ]
        self.champion = "m2-sintetico"
        self.competition = "39"
        self.predictions = {"m2-sintetico": stored_prediction()}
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

    def fixture_prediction(self, fixture_id, version_id):
        self._called("fixture_prediction", fixture_id, version_id)
        if fixture_id not in self.records:
            return None
        asked = version_id or self.champion
        known = asked is not None and asked in [m.id for m in self.models]
        found = self.predictions.get(asked)
        return PredictionLookup(self.competition, self.champion, known, found)

    def list_models(self, after, limit):
        self._called("list_models", after, limit)
        rows = after_key(self.models, lambda row: row.id, after, limit)
        return rows, replace(self.scope, matches=len(self.models))

    def model_metrics(self, version_id, split, segment):
        self._called("model_metrics", version_id, split, segment)
        found = next((m for m in self.models if m.id == version_id), None)
        if found is None:
            return None
        rows = tuple(
            row
            for row in self.metrics
            if split in (None, row.split) and segment in (None, row.segment)
        )
        return found, rows
