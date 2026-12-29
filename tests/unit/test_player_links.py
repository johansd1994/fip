"""The rule that links stored players to another source. Invented names only."""

from datetime import UTC, datetime, timedelta

import pytest

from src.domain.fixtures import Stage
from src.domain.player_links import (
    Candidate,
    ExistingPlayer,
    Reason,
    SheetEntry,
    SourceMatch,
    StoredFixture,
    build_candidates,
    link_players,
    name_method,
    pair_matches,
)

HOME = (1, "2024")
OTHER = (2, "2024")


def existing(player_id=1, name="A. Adams", teams=(HOME,), absences=()):
    return ExistingPlayer(player_id, (name,), frozenset(teams), frozenset(absences))


def candidate(player_id=100, name="Alan Adams", teams=(HOME,), played=(), unknown=()):
    return Candidate(
        player_id,
        name,
        None,
        frozenset(teams),
        frozenset(played),
        frozenset(unknown),
    )


def decide(players, candidates, linked_teams=(1, 2)):
    found = link_players(players, candidates, frozenset(linked_teams))
    return {d.player_id: d for d in found}


def only(players, candidates, **values):
    return decide(players, candidates, **values)[players[0].player_id]


@pytest.mark.parametrize(
    "ours, theirs",
    [
        ("A. Muller", "Álan Müller"),
        ("A. Odegaard", "Alan Ødegaard"),
        ("A. Smith-Jones", "Alan Smith Jones"),
        ("A. Smith Jones", "Alan Smith-Jones"),
        ("A. O&apos;Hara", "Alan O’Hara"),
        ("A. OHara", "Alan O'Hara"),
        ("A. de Vries", "Alan de Vries"),
        ("A. Ruiz Soto", "Alan Ruiz Soto"),
        ("A. Soto", "Alan Ruiz Soto"),
        ("A. B. Adams", "Alan Brian Adams"),
        ("A. B. Adams", "Alan Adams"),
    ],
)
def test_initial_and_surname_ignore_accents_and_punctuation(ours, theirs):
    assert name_method((ours,), (theirs,)) == "initial_surname"


@pytest.mark.parametrize(
    "ours, theirs",
    [
        ("B. Adams", "Alan Adams"),
        ("A. Adam", "Alan Adams"),
        ("A. Ruiz", "Alan Ruiz Soto"),  # the first of two surnames is not enough
        ("A. C. Adams", "Alan Brian Adams"),
        ("Adams", "Alan Adams"),
        ("Alan Adams", "Andrew Adams"),
        ("A. Adams", "Adams"),
    ],
)
def test_names_that_do_not_match(ours, theirs):
    assert name_method((ours,), (theirs,)) is None


def test_a_whole_name_matches_the_name_or_the_short_name():
    assert name_method(("Álan Adams",), ("Alan Adams",)) == "full_name"
    assert name_method(("Adinho",), ("Alan Souza", "Adinho")) == "full_name"


def test_a_single_candidate_is_linked():
    decision = only([existing()], [candidate()])
    assert (decision.reason, decision.method, decision.candidate_id) == (
        None,
        "initial_surname",
        100,
    )


def test_two_teammates_with_the_same_initial_and_surname_are_never_linked():
    both = [candidate(100), candidate(101, "Andrew Adams")]
    assert only([existing()], both).reason is Reason.SEVERAL_CANDIDATES
    # Also when the second carries the surname before another one.
    both = [candidate(100), candidate(101, "Andrew Adams Soto")]
    assert only([existing()], both).reason is Reason.SEVERAL_CANDIDATES


def test_a_player_with_two_teams_needs_one_person_across_both():
    player = existing(teams=(HOME, OTHER))
    moved = candidate(teams=(HOME, OTHER))
    assert only([player], [moved]).candidate_id == 100
    namesake = [candidate(100), candidate(101, "Andrew Adams", teams=(OTHER,))]
    assert only([player], namesake).reason is Reason.SEVERAL_CANDIDATES


def test_a_candidate_of_another_team_or_season_does_not_count():
    far = [candidate(teams=(OTHER,)), candidate(101, teams=((1, "2023"),))]
    assert only([existing()], far).reason is Reason.NO_CANDIDATE


def test_two_stored_players_claiming_one_candidate_link_neither():
    players = [existing(1), existing(2, "Alan Adams")]
    found = decide(players, [candidate()])
    assert {d.reason for d in found.values()} == {Reason.SHARED_CANDIDATE}


def test_playing_a_match_reported_as_certain_absence_contradicts():
    decision = only([existing(absences=(7, 8))], [candidate(played=(8,))])
    assert decision.reason is Reason.CONTRADICTED_BY_ABSENCE
    assert only([existing(absences=(7,))], [candidate(played=(8,))]).reason is None


def test_unknown_participation_is_not_taken_as_absent():
    decision = only([existing(absences=(7,))], [candidate(unknown=(7,))])
    assert decision.reason is Reason.PARTICIPATION_UNKNOWN


def test_players_without_a_team_or_a_linked_team_are_reported():
    assert only([existing(teams=())], [candidate()]).reason is Reason.NO_TEAM_SEASON
    unlinked = only([existing()], [], linked_teams=())
    assert unlinked.reason is Reason.TEAM_NOT_LINKED


def sheet(match_id=10, player_id=100, team=901, **values):
    values = {"started": False, "minute_on": None, "minutes": 0} | values
    return SheetEntry(match_id, "2024", team, player_id, **values)


def test_candidates_resolve_merged_ids_and_read_participation():
    sheets = [
        sheet(10, player_id=99, started=True, minutes=90),
        sheet(11),  # unused on the bench
        sheet(12, minute_on=90),  # came on in stoppage time
        sheet(13, minutes=None),  # nothing says whether they played
        sheet(14, team=999),  # a team that is not linked
    ]
    [found] = build_candidates(
        sheets,
        {100: ("Alan Adams", "A. Adams")},
        merges={99: 100},
        teams={"901": 1},
        fixtures={10: 1010, 11: 1011, 12: 1012, 13: 1013},
    )
    assert found.player_id == 100 and found.teams == {HOME}
    assert found.played == {1010, 1012} and found.unknown == {1013}
    assert found.sheets == {"2024": 4} and found.appearances == {"2024": 2}


def test_matches_are_paired_in_memory_by_season_and_teams():
    day = datetime(2024, 9, 1, 14, tzinfo=UTC)
    league, cup = Stage.REGULAR_SEASON, Stage.GROUP
    source = [
        SourceMatch(10, 39, "2024", 1, 2, day + timedelta(days=30), league),
        SourceMatch(11, 2, "2024", 1, 2, day, cup),
        SourceMatch(12, 2, "2024", 3, 4, day, cup),
    ]
    stored = [
        StoredFixture(1010, 39, "2024", 1, 2, day, league),
        StoredFixture(1011, 2, "2024", 1, 2, day + timedelta(days=1), cup),
        StoredFixture(1111, 2, "2024", 1, 2, day + timedelta(days=60), Stage.KNOCKOUT),
        StoredFixture(1012, 2, "2024", 3, 4, day + timedelta(days=20), cup),
    ]
    assert pair_matches(source, stored) == {10: 1010, 11: 1011}
