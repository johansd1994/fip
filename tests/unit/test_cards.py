"""The yellow card forecast on synthetic matches: rules, leakage and report."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from src.domain.cards import (
    Appearance,
    CardMatch,
    History,
    Player,
    Tally,
    at_least,
    booked,
    booking_probability,
    lineup_factor,
    position_group,
)
from src.pipelines.cards.data import SeasonNotAllowed, assemble
from src.pipelines.cards.evaluate import (
    Lineup,
    NotEnoughData,
    Team,
    chances,
    deciles,
    evaluate,
    replay,
)
from src.pipelines.cards.report import rounded, summary

START = datetime(2022, 8, 6, 15, tzinfo=UTC)
TEAMS = (1, 2, 3, 4)


def appearance(player, team, *, yellow=False, starter=True, minutes=90.0, red=False):
    position = "GK" if player % 100 == 0 else "CD-L" if player % 100 < 5 else "CM"
    return Appearance(player, team, starter, position, minutes, yellow, red)


def sheet(team, booked_players=()):
    """Eleven starters team*100 .. team*100+10."""
    return tuple(
        appearance(team * 100 + n, team, yellow=n in booked_players) for n in range(11)
    )


def match(number, home, away, kickoff, players, *, season="2022", counts=True):
    return CardMatch(
        fixture_id=number,
        league="L",
        season=season,
        counts=counts,
        home=home,
        away=away,
        kickoff=kickoff,
        cutoff=kickoff - timedelta(hours=1),
        known_at=kickoff + timedelta(hours=24),
        players=players,
    )


def two_seasons(weeks=40):
    found = []
    for season, year in (("2022", 2022), ("2023", 2023)):
        for week in range(weeks):
            when = START.replace(year=year) + timedelta(weeks=week)
            pairs = ((1, 2), (3, 4)) if week % 2 else ((2, 3), (4, 1))
            for n, (home, away) in enumerate(pairs):
                players = sheet(home, (1, 2 + week % 3)) + sheet(away, (week % 5,))
                number = year * 1000 + week * 2 + n
                found.append(match(number, home, away, when, players, season=season))
    return found


def test_a_team_total_is_unknown_when_someone_who_played_lacks_cards():
    known = [appearance(1, 1, yellow=True), appearance(2, 1)]
    bench = appearance(3, 1, yellow=None, starter=False, minutes=None)
    assert booked([*known, bench]) == 1
    assert booked([*known, appearance(3, 1, yellow=None)]) is None
    assert booked([bench]) is None


@pytest.mark.parametrize(
    "code, group",
    [
        ("G", "keeper"),
        ("CD-R", "defender"),
        ("LB", "defender"),
        ("DM", "midfield"),
        ("AM-L", "midfield"),
        ("CF-L", "forward"),
        ("F", "forward"),
        (None, None),
    ],
)
def test_positions_are_grouped(code, group):
    assert position_group(code) == group


def test_shrinkage_goes_from_the_prior_to_the_observed_value():
    assert Tally().factor(2.0, 2.4, 10) == 1.0
    often = Tally(yellows=44, at_home=5, away=5)  # twice the expected 22
    assert 1.0 < often.factor(2.0, 2.4, 40) < often.factor(2.0, 2.4, 5) < 2.0
    new = Player(1, 0, 0, 0.002, 0.003, 80, 80)
    assert new.rate_factor(900, by_position=False) == pytest.approx(1.0)
    assert new.rate_factor(900, by_position=True) == pytest.approx(1.5)
    assert lineup_factor([new], 900, False) == pytest.approx(1.0)
    assert lineup_factor([], 900, False) is None


def test_probabilities():
    assert booking_probability(0.2, 1.0) == pytest.approx(0.2)
    assert booking_probability(0.2, 2.0) == pytest.approx(0.36)
    assert at_least(0, 3.0) == 1.0
    assert at_least(1, 2.0) == pytest.approx(1 - 2.718281828459045**-2)


def test_a_match_of_the_same_day_is_not_known_yet():
    first = match(1, 1, 2, START, sheet(1, (1,)) + sheet(2, (1,)))
    later = match(2, 3, 4, START + timedelta(hours=5), sheet(3) + sheet(4))
    rows, left = replay([first, later], None)
    assert rows == []
    assert left["no_league_history"] == 4


def test_later_cards_never_change_an_earlier_forecast():
    matches = two_seasons(8)
    split = matches[10].kickoff
    changed = [
        (
            replace(m, players=sheet(m.home, range(9)) + sheet(m.away, range(9)))
            if m.kickoff >= split
            else m
        )
        for m in matches
    ]

    def forecasts(found):
        ids = {m.fixture_id for m in matches if m.kickoff <= split}
        return [
            (r.context, [s.known for s in r.elevens["probable"]])
            for r in replay(found, None)[0]
            if r.fixture_id in ids
        ]

    assert forecasts(matches)
    assert forecasts(matches) == forecasts(changed)


def test_an_id_in_two_clubs_is_left_out_only_from_then_on():
    history = History()
    history.add(match(1, 1, 2, START, sheet(1) + sheet(2)))
    # A cup match, which only shows identities: player 100 for another club.
    elsewhere = (appearance(100, 9),)
    history.add(match(2, 9, 8, START + timedelta(days=2), elsewhere, counts=False))
    assert history.mixed == set()
    history.add(match(3, 9, 8, START + timedelta(hours=30), elsewhere, counts=False))
    assert history.mixed == {100}
    assert history.previous_eleven(1) == tuple(range(100, 111))
    assert history.previous_eleven(9) is None


def test_a_new_player_of_a_team_without_history_gets_the_league():
    matches = [
        match(1, 1, 2, START, sheet(1, (1, 2)) + sheet(2, (3,))),
        match(2, 3, 4, START + timedelta(weeks=1), sheet(3) + sheet(4)),
    ]
    rows, _ = replay(matches, None)
    row = rows[0]
    assert row.elevens["probable"] == ()
    starter = row.elevens["actual"][1]
    assert starter.known.minutes == 0
    assert row.context.attack == Tally()


def test_without_a_known_position_the_prior_is_the_league_rate():
    # The one starter without a position is booked every time.
    nowhere = replace(appearance(999, 1, yellow=True), position=None)
    history = History()
    history.add(match(1, 1, 2, START, (*sheet(1, (1,)), nowhere, *sheet(2, (3,)))))
    target = match(2, 1, 2, START + timedelta(weeks=1), ())
    new = history.player(target, 12345)
    assert new.position_rate == new.league_rate
    assert history.player(target, 999).position_rate == new.league_rate


def test_too_little_data_to_choose_is_said():
    with pytest.raises(NotEnoughData, match="2022"):
        evaluate(two_seasons(4))
    unknown = [
        (
            replace(m, players=tuple(replace(p, yellow=None) for p in m.players))
            if m.season == "2023"
            else m
        )
        for m in two_seasons()
    ]
    with pytest.raises(NotEnoughData, match="2023"):
        evaluate(unknown)


def test_deciles_have_equal_sizes():
    found = deciles([(i / 100, i % 2) for i in range(100)])
    assert [d["n"] for d in found] == [10] * 10
    assert found[0]["predicted"] == pytest.approx(0.045)


def test_the_report_is_deterministic_and_compares_in_order():
    matches = two_seasons()
    report = evaluate(matches)
    assert rounded(report) == rounded(evaluate(list(reversed(matches))))
    assert report["season_guard"] == ["2022", "2023"]
    probable = report["results"]["probable"]
    assert [s["candidate"] for s in probable["starters"]["steps"]] == [
        "team",
        "starters",
    ]
    assert probable["team"]["loss"]["league"]["n"] == 160
    assert report["results"]["reds"]["observed"] == 0
    assert "Con titulares probables" in summary(rounded(report))


def test_the_team_piece_reads_no_lineup():
    rows, _ = replay(two_seasons(8), None)
    row = rows[-1]
    found = [
        chances(starter, row, Team(10, None), Lineup(strength, by_position, None, w))
        for starter in row.elevens["probable"]
        for strength, by_position, w in ((900, False, 0.5), (450, True, 1.0))
    ]
    assert {f["league"] for f in found} == {row.context.starter_share}
    assert len({f["team"] for f in found}) == 1
    assert len({f["starters"] for f in found}) > 2


@pytest.mark.parametrize("season", ["2024", "2025", "2026"])
def test_a_later_season_is_refused(season):
    with pytest.raises(SeasonNotAllowed):
        assemble([], [{"season": season}], [])
    with pytest.raises(SeasonNotAllowed):
        assemble([{"season": season}], [], [])
