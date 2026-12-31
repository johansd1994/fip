"""In-memory query ports for the API tests. Invented ids and names only."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from src.application.jobs import Job, JobState
from src.application.queries.calibration import CalibrationSource
from src.application.queries.cards import (
    CardPerformanceSource,
    StoredCards,
    StoredCardSide,
)
from src.application.queries.common import Scope
from src.application.queries.data import QuotaUsage, RunRow
from src.application.queries.fixtures import (
    FixtureRecord,
    FixtureRow,
    Ref,
    Revision,
    ScorePair,
    Venue,
)
from src.application.queries.leagues import (
    CoverageCount,
    CoverageRow,
    LeagueMatch,
    LeagueMatches,
    LeagueRow,
    SeasonCoverage,
)
from src.application.queries.match_detail import (
    Event,
    FixtureCollected,
    Injury,
    Snapshot,
    Statistic,
)
from src.application.queries.models import MetricRow, ModelRow
from src.application.queries.player_teams import SeenWith
from src.application.queries.players import PlayerRow, PlayerStat, PlayerStats
from src.application.queries.predictions import PredictionLookup, StoredPrediction
from src.application.queries.teams import (
    MatchMetrics,
    SquadCandidate,
    SquadSheets,
    TeamMatches,
    TeamRow,
)
from src.application.queries.upcoming import (
    CountingRows,
    ModelRef,
    PerformanceSource,
    StoredUpcoming,
    UpcomingRow,
)
from src.domain.match_detail import SnapshotKind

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


def league_match(home_goals, away_goals, *, shots=None, xg=None):
    return LeagueMatch(home_goals, away_goals, shots, xg)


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


PLAYER = Ref(100, "Jugador Sintético")


def player_row(player_id, name, *seen):
    return PlayerRow(player_id, name, name.lower(), seen)


# NOW is in the season 2025: one club now, another before.
PLAYER_SEEN = (
    SeenWith(HOME, "2025", (OBSERVED, 1), frozenset({1, 2, 3}), 180.0),
    SeenWith(AWAY, "2024"),
)


def event(sequence):
    return Event(sequence, HOME, PLAYER, None, None, "Card", "Yellow Card", 10, None)


RUN_A, RUN_B, RUN_C = (f"00000000-0000-0000-0000-00000000000{n}" for n in "abc")


def run_row(run_id, **changes):
    row = RunRow(
        run_id,
        "api_football",
        "transform details",
        "succeeded",
        OBSERVED,
        OBSERVED,
        0,
        4,
        None,
    )
    return replace(row, **changes)


def stored_upcoming(version_id="m1-sintetico", family="m1", **changes):
    row = StoredUpcoming(
        version_id=version_id,
        family=family,
        computed_at=NOW,
        published_at=NOW,
        probabilities=(0.5, 0.2, 0.3),
        expected_goals=None,
        matrix=None,
        trained_through=NOW - timedelta(days=2),
        warnings=("stale_results",),
    )
    return replace(row, **changes)


def counting_rows():
    matrix = ((0.15, 0.1), (0.3, 0.1), (0.05, 0.2), (0.1, 0.0))
    goals = stored_upcoming(
        "m3-sintetico",
        "m3",
        probabilities=(0.45, 0.25, 0.3),
        expected_goals=(1.5, 1.0),
        matrix=matrix,
        warnings=("stale_results", "rho_clipped"),
    )
    return CountingRows(stored_upcoming(), goals)


def stored_cards():
    home = StoredCardSide(
        2.0,
        1.9,
        NOW - timedelta(days=7),
        tuple((Ref(n, f"Jugador Sintético {n}"), (4 - n) / 10) for n in (1, 2, 3, 4)),
    )
    away = StoredCardSide(2.5, 2.2, None, ())
    return StoredCards("c1", NOW, NOW, home, away, 0.09, ("low_history",))


_COUNTING = object()


def upcoming_row(fixture_id, *, competition="39", stored=_COUNTING, **changes):
    row = UpcomingRow(
        fixture_id,
        NOW + timedelta(days=1),
        competition,
        LEAGUE,
        "2025",
        HOME,
        AWAY,
        counting_rows() if stored is _COUNTING else stored,
    )
    return replace(row, **changes)


class FakeQueries:
    """One object implements every port; calls records what was asked."""

    job_id = "00000000-0000-0000-0000-000000000001"

    def __init__(self):
        self.leagues = [league(n) for n in (1, 2, 3)]
        # Same kickoff on purpose: the id breaks the tie.
        self.fixtures = [fixture(n) for n in (1, 2, 3)]
        self.records = {5: record()}
        self.league_rows = {
            1: [
                league_match(2, 1, shots=20.0, xg=2.5),
                league_match(1, 1),
                league_match(0, 2, shots=0.0),
            ],
            2: [],
        }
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
        self.calibrated = CalibrationSource("m2", 0, (), Scope(0, 0, None, None, ()))
        self.competition = "39"
        self.predictions = {"m2-sintetico": stored_prediction()}
        self.published = (KICKOFF, KICKOFF)
        self.details = {
            SnapshotKind.INJURIES: (Injury(HOME, PLAYER, "Questionable", "Knee"),),
            SnapshotKind.EVENTS: tuple(event(n) for n in (0, 1, 2)),
            SnapshotKind.STATISTICS: (Statistic(HOME, "red_cards", None, "count"),),
        }
        self.snapshot = Snapshot(7, OBSERVED, "api_football")
        # One match with 45 minutes, one unused (0) and one of unknown length.
        self.player_stats = tuple(
            PlayerStat(fixture_id, code, value, unit)
            for fixture_id, minutes, shots, rating in (
                (1, 45.0, 2.0, 7.0),
                (2, 0.0, 5.0, None),
                (3, None, None, 6.0),
            )
            for code, value, unit in (
                ("games.minutes", minutes, "minutes"),
                ("shots.total", shots, "count"),
                ("games.rating", rating, "rating"),
            )
        )
        self.collected = 4
        # The same name twice: only the team, the matches and the id differ.
        self.players = [
            player_row(100, "Jugador Sintético", *PLAYER_SEEN),
            player_row(101, "Jugador Sintético", SeenWith(AWAY, "2024")),
        ]
        cover = {"events": CoverageCount(0, 380, OBSERVED, "api_football")}
        self.coverage = [
            CoverageRow(n, LEAGUE, "2023", 380, cover | {"injuries": None})
            for n in (1, 2)
        ]
        self.runs = [run_row(RUN_B), run_row(RUN_A)]
        self.usage = QuotaUsage(3, 2, 1, None, OBSERVED, OBSERVED, 97, 9)
        self.jobs = {}  # by idempotency key
        # The same kickoff on purpose: the id breaks the tie.
        self.upcoming = [upcoming_row(n) for n in (1, 2, 3)]
        self.counting = None
        self.cards = None
        self.card_matches = []
        self.champion_ref = ModelRef("m1-sintetico", "m1")
        self.goals_ref = ModelRef("m3-sintetico", "m3")
        self.measured = []
        self.calls = []
        self.error = None

    def _called(self, name, *args):
        if self.error:
            raise self.error
        self.calls.append((name, *args))

    def add(self, key, job_type):
        self._called("add", key, job_type)
        new = Job(self.job_id, job_type, JobState.QUEUED, 0, NOW, NOW, None, None, None)
        return self.jobs.setdefault(key, new)

    def job(self, job_id):
        self._called("job", job_id)
        if job_id != self.job_id:
            return None
        return self.add("synthetic-read", "refresh_metrics")

    def list_leagues(self, filters, after, limit):
        self._called("list_leagues", filters, after, limit)
        key = lambda row: (row.sort_key, row.id)  # noqa: E731
        return after_key(self.leagues, key, after, limit), self.scope

    def league_matches(self, league_id, filters):
        self._called("league_matches", league_id, filters)
        rows = self.league_rows.get(league_id)
        if rows is None:
            return None
        ref = Ref(league_id, LEAGUE.name)
        scope = replace(self.scope, matches=len(rows))
        return LeagueMatches(ref, tuple(rows), scope, "team_match_metrics-1")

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
        return PredictionLookup(
            self.competition,
            self.champion,
            known,
            found,
            KICKOFF,
            self.published,
            self.counting,
            self.cards,
        )

    def upcoming_fixtures(self, after, until, league_id, key, limit):
        self._called("upcoming_fixtures", league_id, key, limit)
        order = lambda row: (row.kickoff_at.isoformat(), row.id)  # noqa: E731
        rows = [
            row
            for row in sorted(self.upcoming, key=order)
            if after < row.kickoff_at <= until and league_id in (None, row.league.id)
        ]
        return after_key(rows, order, key, limit), self.scope

    def card_performance(self):
        self._called("card_performance")
        scope = self.scope if self.card_matches else Scope(0, 0, None, None, ())
        return CardPerformanceSource(tuple(self.card_matches), scope)

    def performance(self):
        self._called("performance")
        scope = self.scope if self.measured else Scope(0, 0, None, None, ())
        return PerformanceSource(
            self.champion_ref, self.goals_ref, tuple(self.measured), scope
        )

    def fixture_rows(self, fixture_id, kind, as_of, after, limit):
        self._called("fixture_rows", fixture_id, kind, as_of, after, limit)
        if fixture_id not in self.records:
            return None
        stored = kind in self.details and not (as_of and as_of < OBSERVED)
        rows = self.details[kind] if stored else ()
        if after is not None:
            rows = tuple(row for row in rows if row.sequence > after)
        return FixtureCollected(
            "FT", KICKOFF, self.snapshot if stored else None, rows[:limit]
        )

    def list_players(self, search, after, limit):
        self._called("list_players", search, after, limit)
        key = lambda row: (row.sort_key, row.id)  # noqa: E731
        return after_key(self.players, key, after, limit), self.scope

    def player_matches(self, player_id, filters):
        self._called("player_matches", player_id, filters)
        if player_id != PLAYER.id:
            return None
        matches = len({row.fixture_id for row in self.player_stats})
        scope = replace(self.scope, matches=matches)
        return PlayerStats(
            PLAYER, self.player_stats, self.collected, scope, PLAYER_SEEN
        )

    def squad_sheets(self, team_id, season):
        self._called("squad_sheets", team_id, season)
        if team_id != HOME.id:
            return None
        candidate = SquadCandidate(PLAYER, "jugador sintetico", "G", 1, PLAYER_SEEN)
        return SquadSheets(HOME, (candidate,), self.scope)

    def list_coverage(self, filters, after, limit):
        self._called("list_coverage", filters, after, limit)
        rows = after_key(self.coverage, lambda row: row.season_id, after, limit)
        return rows, self.scope

    def list_runs(self, filters, after, limit):
        self._called("list_runs", filters, after, limit)
        rows = [r for r in self.runs if after is None or r.run_id < after[1]]
        return rows[:limit], replace(self.scope, matches=len(self.runs))

    def quota_usage(self, provider, account, now):
        self._called("quota_usage", provider, account, now)
        return self.usage

    def list_models(self, after, limit):
        self._called("list_models", after, limit)
        rows = after_key(self.models, lambda row: row.id, after, limit)
        return rows, replace(self.scope, matches=len(self.models))

    def calibration(self, version_id, block_prefix):
        self._called("calibration", version_id, block_prefix)
        known = version_id in [m.id for m in self.models]
        return self.calibrated if known else None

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
