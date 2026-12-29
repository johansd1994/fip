from datetime import UTC, datetime, timedelta

import pytest

from src.domain.fixtures import InvalidFixture, Stage
from src.domain.matching import (
    FixtureCandidate,
    match_fixture,
    match_opponent,
    match_team,
)

KICKOFF = datetime(2025, 9, 1, 14, 0, tzinfo=UTC)


def candidate(fixture_id=1, days=0, stage=Stage.KNOCKOUT, hours=0):
    return FixtureCandidate(
        fixture_id, KICKOFF + timedelta(days=days, hours=hours), stage
    )


def test_no_candidate_means_a_new_fixture():
    assert match_fixture(KICKOFF, Stage.KNOCKOUT, []) is None


@pytest.mark.parametrize("days", [-3, 0, 3])
def test_within_three_days_is_the_same_match(days):
    assert match_fixture(KICKOFF, Stage.KNOCKOUT, [candidate(days=days)]) == 1


def test_a_league_season_crosses_a_pair_once_whatever_the_date():
    found = [candidate(days=90, stage=Stage.REGULAR_SEASON)]
    assert match_fixture(KICKOFF, Stage.REGULAR_SEASON, found) == 1


@pytest.mark.parametrize("days, hours", [(3, 1), (-20, 0)])
def test_outside_the_window_in_the_same_stage_is_rejected(days, hours):
    with pytest.raises(InvalidFixture) as error:
        match_fixture(KICKOFF, Stage.KNOCKOUT, [candidate(days=days, hours=hours)])
    assert error.value.rule_id == "DQ_FIXTURE_MATCH"


def test_another_stage_outside_the_window_is_another_match():
    found = [candidate(days=60, stage=Stage.GROUP)]
    assert match_fixture(KICKOFF, Stage.KNOCKOUT, found) is None
    assert match_fixture(KICKOFF, Stage.REGULAR_SEASON, found) is None


def test_several_candidates_are_ambiguous():
    with pytest.raises(InvalidFixture):
        match_fixture(KICKOFF, Stage.KNOCKOUT, [candidate(1), candidate(2, days=1)])


def test_a_team_is_linked_only_to_the_single_same_name():
    names = {7: {"atletico ejemplo"}, 8: {"otro club"}}
    assert match_team({"atletico ejemplo"}, names) == 7
    assert match_team({"atletico ejemplo"}, {}) is None


@pytest.mark.parametrize("names", [{7: {"otro"}}, {7: {"uno"}, 8: {"uno"}}])
def test_unmatched_or_ambiguous_team_names_are_rejected(names):
    with pytest.raises(InvalidFixture) as error:
        match_team({"uno"}, names)
    assert error.value.rule_id == "DQ_TEAM_MATCH"


def test_the_calendar_needs_exactly_one_opponent_in_the_window():
    near, far = candidate(1), candidate(2, days=20)
    assert match_opponent(KICKOFF, [(7, near), (8, far)]) == 7
    assert match_opponent(KICKOFF, [(7, near), (8, near)]) is None
    # Even in a league: another week proves nothing about who the other team is.
    league = candidate(days=90, stage=Stage.REGULAR_SEASON)
    assert match_opponent(KICKOFF, [(8, far), (9, league)]) is None
