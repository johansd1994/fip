"""The point-in-time feature engine. All data is synthetic."""

import hashlib
import json
import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from src.domain.features import (
    EloParameters,
    FeatureLeak,
    FeatureRequest,
    ResultRevision,
    build_features,
    result_known_at,
)

DOWNLOADED = datetime(2026, 1, 1, tzinfo=UTC)
START = datetime(2022, 8, 6, 14, 0, tzinfo=UTC)
CALENDAR = {("39", "2022"): frozenset(range(1, 9))}


def day(n, hours=0):
    return START + timedelta(days=n, hours=hours)


def match(
    fixture,
    home,
    away,
    kickoff,
    score=(2, 1),
    *,
    status="FT",
    season="2022",
    league="39",
    form=True,
    seen=DOWNLOADED,
    revision=1,
):
    return ResultRevision(
        fixture_id=fixture,
        league=league,
        season=season,
        home=home,
        away=away,
        kickoff=kickoff,
        status=status,
        goals_home=None if score is None else score[0],
        goals_away=None if score is None else score[1],
        available_at=seen,
        sequence=("p", revision),
        counts_for_form=form,
    )


def request(fixture, home, away, kickoff, *, season="2022", league="39"):
    return FeatureRequest(fixture, home, away, league, season, kickoff)


def build(matches, requests, calendar=CALENDAR):
    return {r.fixture_id: r for r in build_features(matches, calendar, requests)}


def values(matches, target, calendar=CALENDAR):
    return build(matches, [target], calendar)[target.fixture_id].values


def season_of(team, scores, opponent=2, start=0):
    """team plays at home every 7 days."""
    return [
        match(100 + start + n, team, opponent, day(7 * (start + n)), score)
        for n, score in enumerate(scores)
    ]


def test_cutoff_is_one_hour_before_kickoff():
    assert request(1, 1, 2, START).cutoff == START - timedelta(minutes=60)


def test_hand_computed_averages_and_elo():
    scores = [(2, 0), (1, 1), (0, 3), (4, 1), (1, 0)]
    found = values(season_of(1, scores), request(1, 1, 2, day(40)))
    assert found["home_goals_for_avg_5"] == pytest.approx(8 / 5)
    assert found["home_goals_against_avg_5"] == pytest.approx(5 / 5)
    assert found["home_points_avg_5"] == pytest.approx(10 / 5)
    assert found["away_goals_for_avg_5"] == pytest.approx(5 / 5)
    assert found["away_points_avg_5"] == pytest.approx(4 / 5)
    assert found["home_matches_known"] == found["away_matches_known"] == 5
    assert found["home_goals_for_avg_10"] is None
    assert found["home_points_avg_10"] is None


def test_ten_match_window_uses_the_latest_ten():
    scores = [(9, 9)] + [(1, 0)] * 10
    found = values(season_of(1, scores), request(1, 1, 2, day(90)))
    assert found["home_goals_for_avg_10"] == 1
    assert found["home_goals_against_avg_10"] == 0
    assert found["home_points_avg_10"] == 3


def test_elo_is_updated_match_by_match():
    one = match(1, 1, 2, day(0), (1, 0))
    first = values([one], request(2, 1, 2, day(7)))
    # 20 * (1 - 1 / (1 + 10 ** (-60 / 400)))
    assert first["home_elo"] == pytest.approx(1508.2900, abs=1e-3)
    assert first["away_elo"] == pytest.approx(1491.7100, abs=1e-3)
    assert first["elo_diff"] == pytest.approx(16.5800, abs=1e-3)
    two = match(2, 2, 1, day(7), (1, 1))
    second = values([one, two], request(3, 1, 2, day(14)))
    home_before, away_before = 1491.7100, 1508.2900
    expected = 1 / (1 + 10 ** ((away_before - home_before - 60) / 400))
    change = 20 * (0.5 - expected)
    assert second["away_elo"] == pytest.approx(home_before + change, abs=1e-3)
    assert second["home_elo"] == pytest.approx(away_before - change, abs=1e-3)


def test_missing_history_is_null_never_zero():
    found = values([], request(1, 1, 2, day(0)))
    for side in ("home", "away"):
        for name in (
            "goals_for_avg_5",
            "goals_for_avg_10",
            "goals_against_avg_5",
            "goals_against_avg_10",
            "points_avg_5",
            "points_avg_10",
            "venue_points_avg_5",
            "rest_days",
        ):
            assert found[f"{side}_{name}"] is None, name
        assert found[f"{side}_matches_known"] == 0
        assert found[f"{side}_matches_14d"] == 0
        assert found[f"{side}_elo"] == 1500
    assert found["elo_diff"] == 0


def test_changing_a_future_result_changes_nothing_before_it():
    matches = season_of(1, [(1, 0)] * 6)
    requests = [request(m.fixture_id, m.home, m.away, m.kickoff) for m in matches]
    canary = matches[:-1] + [match(105, 1, 2, day(35), (0, 9))]
    assert build(matches, requests) == build(canary, requests)
    after = request(999, 1, 2, day(60))
    assert values(matches, after) != values(canary, after)


@pytest.mark.parametrize(
    ("late", "known"),
    [(timedelta(0), 1), (timedelta(seconds=1), 0)],
)
def test_the_cutoff_boundary_is_inclusive(late, known):
    target = request(2, 1, 2, day(7))
    # A correction is known when observed, so it can sit exactly on the cutoff.
    old = match(1, 1, 2, day(0), (1, 0), seen=day(0, 3))
    new = match(1, 1, 2, day(0), (0, 1), seen=target.cutoff + late, revision=2)
    found = values([old, new], target)
    # The home side lost in the correction and won before it.
    assert (found["home_elo"] < 1500) is bool(known)


def test_first_result_downloaded_late_is_known_a_day_after_kickoff():
    old = match(1, 1, 2, day(0))
    at = day(1) + timedelta(minutes=60)
    assert values([old], request(2, 1, 2, at))["home_matches_known"] == 1
    early = at - timedelta(seconds=1)
    assert values([old], request(2, 1, 2, early))["home_matches_known"] == 0
    assert result_known_at([old]) == {1: day(1)}


def test_first_result_observed_early_keeps_its_own_time():
    old = match(1, 1, 2, day(0), seen=day(0, 3))
    assert result_known_at([old]) == {1: day(0, 3)}


def test_the_same_fixture_result_is_never_used():
    own = match(2, 1, 2, day(7), (5, 0))
    found = values([own], request(2, 1, 2, day(7)))
    assert found["home_matches_known"] == 0 and found["home_elo"] == 1500


def test_a_late_correction_only_affects_later_cutoffs():
    old = match(1, 1, 2, day(0), (1, 0), seen=day(10))
    fix = match(1, 1, 2, day(0), (0, 1), seen=day(20), revision=2)
    before, after = request(2, 1, 2, day(14)), request(3, 1, 2, day(28))
    found = build([old, fix], [before, after])
    assert found[2].values == values([old], before)
    assert found[3].values["home_elo"] < 1500
    assert found[3].values["home_matches_known"] == 1
    assert result_known_at([old, fix]) == {1: day(20)}


def test_a_correction_to_unfinished_removes_the_result():
    old = match(1, 1, 2, day(0), seen=day(10))
    void = match(1, 1, 2, day(0), None, status="AWD", seen=day(20), revision=2)
    before, after = request(2, 1, 2, day(14)), request(3, 1, 2, day(21))
    found = build([old, void], [before, after])
    assert found[2].values["home_matches_known"] == 1
    assert found[3].values == values([], after)
    assert result_known_at([old, void]) == {}


def test_an_older_observation_cannot_replace_a_newer_one():
    # The stale calendar was observed before the result, though after day one.
    stale = match(1, 1, 2, day(0), None, status="NS", seen=day(20))
    done = match(1, 1, 2, day(0), seen=day(30), revision=2)
    found = values([stale, done], request(2, 1, 2, day(40)))
    assert found["home_matches_known"] == 1


def test_a_result_that_arrives_out_of_kickoff_order_rebuilds_the_league():
    first = match(1, 1, 2, day(0), (3, 0))  # known a day after its kickoff
    second = match(2, 3, 1, day(0, 2), (1, 1), seen=day(0, 5))  # known earlier
    target = request(9, 1, 3, day(40))
    early = request(8, 1, 3, day(0, 8))  # sees only the second one
    plain = [match(1, 1, 2, day(0), (3, 0)), match(2, 3, 1, day(0, 2), (1, 1))]
    assert build([first, second], [early, target])[9] == build(plain, [target])[9]


def test_a_correction_rebuilds_to_the_same_state_as_the_corrected_history():
    later = match(2, 2, 1, day(7), (1, 1))
    wrong = match(1, 1, 2, day(0), (1, 0), seen=day(2))
    fix = match(1, 1, 2, day(0), (0, 3), seen=day(9), revision=2)
    target = request(3, 1, 2, day(20))
    fixed = [match(1, 1, 2, day(0), (0, 3)), later]
    early = request(4, 1, 2, day(8))
    found = build([wrong, fix, later], [early, target])
    assert found[3] == build(fixed, [target])[3]


def test_cup_matches_count_for_rest_only():
    league = match(1, 1, 2, day(0), (1, 0))
    cup = match(2, 1, 50, day(5), (9, 9), league="2", form=False)
    target = request(3, 1, 2, day(8))
    found, without = values([league, cup], target), values([league], target)
    assert found["home_rest_days"] == 3 and without["home_rest_days"] == 8
    assert found["home_matches_14d"] == 2 and without["home_matches_14d"] == 1
    changed = {k for k in found if found[k] != without[k]}
    assert changed == {"home_rest_days", "home_matches_14d"}


def test_rest_days_is_exact_and_null_past_thirty_days():
    one = match(1, 1, 2, day(0))
    exact = values([one], request(2, 1, 2, day(3, hours=12)))
    assert exact["home_rest_days"] == 3.5
    assert values([one], request(2, 1, 2, day(30)))["home_rest_days"] == 30
    assert values([one], request(2, 1, 2, day(30, 1)))["home_rest_days"] is None


def test_the_fourteen_day_window_includes_its_start():
    one = match(1, 1, 2, day(0))
    assert values([one], request(2, 1, 2, day(14)))["home_matches_14d"] == 1
    assert values([one], request(2, 1, 2, day(14, 1)))["home_matches_14d"] == 0


def test_venue_form_follows_the_side_being_played():
    matches = [match(n, 1, 2, day(7 * n), (1, 0)) for n in range(5)]
    matches += [match(10 + n, 2, 1, day(40 + 7 * n), (2, 0)) for n in range(4)]
    found = values(matches, request(99, 1, 2, day(100)))
    assert found["home_venue_points_avg_5"] == 3  # team 1 at home
    assert found["away_venue_points_avg_5"] == 0  # team 2 away
    swapped = values(matches, request(99, 2, 1, day(100)))
    assert swapped["home_venue_points_avg_5"] is None  # only four home matches
    assert swapped["away_venue_points_avg_5"] is None


TWO_SEASONS = {
    ("39", "2022"): frozenset({1, 2, 3}),
    ("39", "2023"): frozenset({1, 4}),
}


def test_a_promoted_team_gets_the_mean_elo_of_the_departed():
    old = [match(1, 2, 1, day(0), (3, 0)), match(2, 3, 1, day(7), (1, 0))]
    target = request(3, 4, 1, day(370), season="2023")
    found = values(old, target, TWO_SEASONS)
    previous = values(old, request(9, 2, 3, day(300)), TWO_SEASONS)
    mean = (previous["home_elo"] + previous["away_elo"]) / 2
    assert found["home_elo"] == pytest.approx(mean)
    assert found["home_elo"] != 1500
    assert found["home_matches_known"] == 0
    assert found["home_points_avg_5"] is None


def test_the_promoted_elo_does_not_depend_on_what_was_asked():
    matches = [
        match(1, 2, 1, day(0), (3, 0)),
        match(2, 3, 1, day(7), (1, 0)),
        match(3, 4, 1, day(370), (2, 0), season="2023"),
    ]
    target = request(4, 4, 1, day(380), season="2023")
    earlier = request(5, 4, 1, day(365), season="2023")
    both = build(matches, [earlier, target], TWO_SEASONS)
    assert both[4] == build(matches, [target], TWO_SEASONS)[4]


def test_without_departed_teams_a_newcomer_starts_at_1500():
    calendar = {("39", "2022"): frozenset({1, 2}), ("39", "2023"): frozenset({1, 2, 4})}
    old = [match(1, 1, 2, day(0))]
    found = values(old, request(3, 4, 1, day(370), season="2023"), calendar)
    assert found["home_elo"] == 1500
    assert found["away_elo"] > 1500  # no between-season regression


def test_leagues_keep_separate_pools_and_relegation_does_not_update_them():
    spain = match(1, 11, 12, day(0), league="140")
    playoff = match(2, 1, 2, day(1), (0, 5), form=False)
    found = values([spain, playoff], request(3, 1, 2, day(8)))
    assert found["home_elo"] == 1500 and found["home_matches_known"] == 0
    assert found["home_rest_days"] == 7


def test_input_later_than_the_cutoff_raises():
    # The request disagrees with the stored kickoff of the same fixture.
    with pytest.raises(FeatureLeak, match="DQ05"):
        values([match(2, 1, 2, day(0))], request(2, 1, 2, day(7)))


def _world():
    pairs = [(1, 2), (3, 4), (5, 6), (7, 8), (1, 3), (2, 4), (5, 7), (6, 8)]
    generator = random.Random(1)
    matches, requests = [], []
    for n in range(80):
        home, away = pairs[n % 8]
        if n % 3 == 0:
            home, away = away, home
        score = (generator.randrange(4), generator.randrange(4))
        matches.append(match(n, home, away, day(2 * n), score))
        requests.append(request(n, home, away, day(2 * n)))
    matches[7] = replace(matches[7], available_at=day(16))
    matches.append(
        match(
            7,
            matches[7].home,
            matches[7].away,
            day(14),
            (6, 6),
            seen=day(100),
            revision=2,
        )
    )
    return matches, requests


def test_batch_single_and_shuffled_input_give_the_same_values_and_hash():
    matches, requests = _world()
    batch = build_features(matches, CALENDAR, requests)
    assert batch == [build_features(matches, CALENDAR, [r])[0] for r in requests]
    shuffled_matches, shuffled_requests = list(matches), list(requests)
    random.Random(2).shuffle(shuffled_matches)
    random.Random(3).shuffle(shuffled_requests)
    assert batch == build_features(shuffled_matches, CALENDAR, shuffled_requests)
    assert all(len(row.input_hash) == 64 for row in batch)
    assert len({row.input_hash for row in batch}) == len(batch)


def test_the_hash_does_not_depend_on_the_timezone_of_the_input():
    local = timezone(timedelta(hours=-5))
    one = match(1, 1, 2, day(0))
    other = match(1, 1, 2, day(0).astimezone(local), seen=DOWNLOADED.astimezone(local))
    target = request(2, 1, 2, day(7))
    assert build([one], [target]) == build(
        [other], [request(2, 1, 2, day(7).astimezone(local))]
    )


def test_corrections_seen_at_the_same_instant_apply_in_order():
    later = DOWNLOADED + timedelta(days=1)
    kept = match(1, 1, 3, day(0), (2, 1))
    voided = match(1, 1, 3, day(0), None, status="CANC", seen=later, revision=2)
    restored = match(1, 1, 3, day(0), (5, 0), seen=later, revision=3)
    target = request(9, 1, 2, later + timedelta(days=2))
    found = values([kept, voided, restored], target)
    assert found == values([match(1, 1, 3, day(0), (5, 0))], target)
    assert result_known_at([kept, voided, restored]) == {1: later}


@pytest.mark.parametrize("status,score", [("FT", (2, 1)), ("NS", None)])
def test_a_late_kickoff_correction_neither_blocks_nor_leaks(status, score):
    moved = day(10)
    history = [
        match(1, 1, 3, day(0), (2, 1)),
        match(
            1,
            1,
            3,
            moved,
            score,
            status=status,
            seen=DOWNLOADED + timedelta(days=1),
            revision=2,
        ),
    ]
    found = build(
        history,
        [request(1, 1, 3, moved), request(2, 1, 2, day(5)), request(3, 1, 2, day(14))],
    )
    assert found[1].values["home_matches_known"] == 0
    assert found[2].values["home_matches_known"] == 0  # played later, not known yet
    assert found[3].values["home_matches_known"] == 1


def test_a_result_dated_in_the_future_waits_for_its_match():
    history = [match(1, 1, 3, day(10), seen=day(2))]
    found = build(history, [request(2, 1, 2, day(5)), request(3, 1, 2, day(14))])
    assert found[2].values["home_matches_known"] == 0
    assert found[3].values["home_matches_known"] == 1


def test_a_result_observed_before_kickoff_waits_ninety_minutes():
    early = match(1, 1, 2, day(3), seen=day(3, -2))
    assert result_known_at([early]) == {1: day(3) + timedelta(minutes=90)}


def test_default_elo_values_and_hashes_are_those_of_pre_match_1():
    """Frozen before the Elo parameters became configurable (sprint 05)."""
    matches, requests = _world()
    rows = build_features(matches, CALENDAR, requests)
    hashes = "".join(row.input_hash for row in rows)
    payload = json.dumps([row.values for row in rows], sort_keys=True)
    assert hashlib.sha256(hashes.encode()).hexdigest() == (
        "8c94a32a4b979e28dfde9b1433d1b00cf77e14e9c8bde618c1581ddb73b957ad"
    )
    assert hashlib.sha256(payload.encode()).hexdigest() == (
        "202a433b94806840ec1bc4a4695826a5d1577a804a1f1340df1da5276065a6a5"
    )
    assert rows == build_features(matches, CALENDAR, requests, elo=EloParameters())


def test_other_elo_parameters_change_the_ratings_and_the_hash():
    one = match(1, 1, 2, day(0), (1, 0))
    target = request(2, 1, 2, day(7))
    [tuned] = build_features(
        [one], CALENDAR, [target], elo=EloParameters(k=40, home_advantage=0)
    )
    assert tuned.values["home_elo"] == pytest.approx(1520)
    assert tuned.values["away_elo"] == pytest.approx(1480)
    assert tuned.input_hash != build([one], [target])[2].input_hash
