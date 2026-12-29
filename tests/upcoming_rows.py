"""A synthetic league history for the upcoming predictions. Invented ids only."""

import random
from datetime import UTC, datetime, timedelta

from src.application.ports import ModelState, UpcomingCandidate, UpcomingInputs
from src.domain.features import FeatureRequest, ResultRevision
from tests.fake_registry import version

LEAGUES = ("39", "140")
FIRST = datetime(2022, 8, 6, 14, 0, tzinfo=UTC)
# The morning of the first match day of February 2024.
INSTANT = datetime(2024, 2, 3, 8, 0, tzinfo=UTC)

CHAMPION = version(
    "m1-test",
    family="m1",
    hyperparameters={"k": 20.0, "home_advantage": 60.0},
    state=ModelState.CHAMPION,
)
GOALS = version(
    "m3-test",
    family="m3",
    hyperparameters={"ridge": 3.0, "half_life": 180.0},
)


def teams(league):
    base = 100 if league == "39" else 200
    return [base + n for n in range(6)]


def season_of(kickoff):
    return str(kickoff.year if kickoff.month >= 7 else kickoff.year - 1)


def revision(request, goals=None, status=None, available=None, number=1):
    home, away = goals or (None, None)
    return ResultRevision(
        fixture_id=request.fixture_id,
        league=request.league,
        season=request.season,
        home=request.home,
        away=request.away,
        kickoff=request.kickoff,
        status=status or ("FT" if goals else "NS"),
        goals_home=home,
        goals_away=away,
        available_at=available or request.kickoff + timedelta(hours=3),
        sequence=("payload", number),
        counts_for_form=True,
    )


def schedule(weeks=100):
    """Weekly rounds of two leagues of six teams."""
    rounds = [
        [(0, 1), (2, 3), (4, 5)],
        [(0, 2), (1, 4), (3, 5)],
        [(0, 3), (2, 4), (5, 1)],
        [(4, 0), (3, 1), (5, 2)],
        [(5, 0), (2, 1), (4, 3)],
    ]
    found = []
    for week in range(weeks):
        for league_no, league in enumerate(LEAGUES):
            for n, (home, away) in enumerate(rounds[week % len(rounds)]):
                kickoff = FIRST + timedelta(weeks=week, hours=2 * n + league_no)
                found.append(
                    FeatureRequest(
                        1 + len(found),
                        teams(league)[home],
                        teams(league)[away],
                        league,
                        season_of(kickoff),
                        kickoff,
                    )
                )
    return found


def candidate(request, status="NS", has_score=False, stage="regular_season"):
    return UpcomingCandidate(
        fixture_id=request.fixture_id,
        league=request.league,
        stage=stage,
        status=status,
        has_score=has_score,
        kickoff=request.kickoff,
        home=request.home,
        away=request.away,
        home_name=f"Club {request.home}",
        away_name=f"Club {request.away}",
    )


def inputs(instant=INSTANT, requests=None, seed=7):
    """Every match before the instant is finished; the next seven days are ahead."""
    requests = requests or schedule()
    scores = random.Random(seed)
    revisions, calendar, candidates = [], {}, []
    for request in requests:
        goals = (scores.randint(0, 3), scores.randint(0, 2))
        revisions.append(
            revision(request, goals)
            if request.kickoff < instant
            else revision(request, available=FIRST)
        )
        key = (request.league, request.season)
        calendar[key] = calendar.get(key, frozenset()) | {request.home, request.away}
        if instant < request.kickoff <= instant + timedelta(days=7):
            candidates.append(candidate(request))
    return UpcomingInputs(
        instant=instant,
        revisions=tuple(revisions),
        calendar=calendar,
        requests=tuple(requests),
        candidates=tuple(candidates),
        overdue_leagues=frozenset(),
        versions=(CHAMPION, GOALS),
    )
