"""Pure rules of the predictions of matches not played yet."""

from datetime import UTC, datetime, timedelta

import pytest

from src.domain import upcoming as rules

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
AHEAD = NOW + timedelta(days=1)


@pytest.mark.parametrize(
    ("instant", "season"),
    [
        (datetime(2026, 12, 29, tzinfo=UTC), 2026),
        (datetime(2027, 6, 30, 12, tzinfo=UTC), 2026),
        # Still June 30 in Bogota.
        (datetime(2027, 7, 1, 4, tzinfo=UTC), 2026),
        (datetime(2027, 7, 1, 5, tzinfo=UTC), 2027),
    ],
)
def test_the_season_starts_in_july_in_bogota(instant, season):
    assert rules.season_of(instant) == season


def skip(status="NS", kickoff=AHEAD, stage="regular_season", has_score=False):
    return rules.skip_reason(status, kickoff, stage, has_score, NOW)


def test_only_a_scheduled_league_match_ahead_is_predicted():
    assert skip() is None
    assert skip(kickoff=NOW) == "already_started"
    assert skip(kickoff=NOW - timedelta(hours=2)) == "already_started"
    assert skip(status="PST") == "not_scheduled"
    assert skip(status="CANC") == "not_scheduled"
    assert skip(status="TBD") == "not_scheduled"
    assert skip(status="FT") == "has_result"
    assert skip(has_score=True) == "has_result"
    assert skip(stage="relegation") == "not_regular_season"


@pytest.mark.parametrize(
    ("probabilities", "clear"),
    [
        ((0.45, 0.20, 0.35), True),
        ((0.44, 0.21, 0.35), False),
        ((0.20, 0.45, 0.35), True),
        ((0.40, 0.20, 0.40), False),
    ],
)
def test_a_clear_favourite_leads_by_ten_points(probabilities, clear):
    assert rules.clear_favourite(probabilities) is clear


def test_models_disagree_only_when_they_favour_different_teams():
    home, away, level = (0.5, 0.2, 0.3), (0.3, 0.2, 0.5), (0.3, 0.4, 0.3)
    assert rules.models_agree(home, (0.6, 0.3, 0.1))
    assert not rules.models_agree(home, away)
    # The draw is no team: a model that separates neither contradicts nobody.
    assert rules.models_agree(home, level)
    # A draw on top with one team ahead of the other still names that team.
    assert not rules.models_agree((0.32, 0.4, 0.28), away)


def test_the_favourite_is_the_likeliest_outcome_home_first_on_a_tie():
    assert rules.favourite((0.2, 0.5, 0.3)) == 1
    assert rules.favourite((0.4, 0.2, 0.4)) == 0


def test_scores_and_over_come_from_the_stored_matrix():
    matrix = [[0.10, 0.05, 0.02], [0.30, 0.20, 0.03], [0.15, 0.10, 0.04]]
    assert rules.likeliest_scores(matrix) == [(1, 0, 0.30), (1, 1, 0.20), (2, 0, 0.15)]
    over = (0.03 + 0.10 + 0.04) / 0.99
    assert rules.over_goals(matrix) == pytest.approx(over)


def test_warnings():
    assert rules.match_warnings(False, (20, 40)) == ()
    assert rules.match_warnings(True, (19, 40)) == ("stale_results", "low_history")
