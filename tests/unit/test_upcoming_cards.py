"""The card forecast of matches not played yet, on synthetic stored rows."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from src.application.ports import CardInputs, UpcomingCandidate
from src.domain import cards
from src.pipelines.cards import upcoming
from src.pipelines.cards.data import SeasonNotAllowed, assemble
from src.pipelines.cards.upcoming_report import describe_cards_run

NOW = datetime(2026, 12, 31, 12, tzinfo=UTC)
NEXT = NOW + timedelta(days=1)
AHEAD = 9000
PAIRS = ((1, 2), (3, 4), (2, 3), (4, 1))


def test_the_frozen_parameters_are_the_ones_chosen_by_t1():
    # docs/ml/03-cards.md, "Candidatos, fijados antes de medir".
    assert cards.FORECAST_VERSION == "c1"
    assert (cards.TEAM_STRENGTH, cards.TEAM_HALF_LIFE) == (20.0, 180.0)
    assert (cards.PLAYER_STRENGTH, cards.PLAYER_HALF_LIFE) == (3600.0, None)
    assert (cards.BY_POSITION, cards.LINEUP_WEIGHT) == (True, 0.5)
    assert cards.TOTAL_WEIGHT == 0.0


def fixture_rows(number, home, away, kickoff, competition="39"):
    current = {
        "fixture_id": number,
        "league": "Liga Sintética",
        "competition": competition,
        "season": "2026",
        "home_team_id": home,
        "away_team_id": away,
        "kickoff_at": kickoff,
        "stage": "regular_season",
    }
    finished = kickoff < NOW
    revision = current | {
        "status": "FT" if finished else "NS",
        "ft_home": 1 if finished else None,
        "ft_away": 0 if finished else None,
        "available_at": kickoff + timedelta(hours=3) if finished else NOW,
        "payload_id": f"p{number}",
        "revision_no": 0,
    }
    return current, revision


def sheet_rows(number, team, kickoff, players=None):
    """Eleven starters; the second one of the list was booked."""
    return [
        {
            "fixture_id": number,
            "team_id": team,
            "player_id": player,
            "is_starter": True,
            "position": "CM",
            "minutes": 90,
            "yellow": int(n == 1),
            "red": 0,
            "available_at": kickoff + timedelta(hours=3),
        }
        for n, player in enumerate(players or [team * 100 + n for n in range(11)])
    ]


def candidate(number=AHEAD, home=1, away=2, kickoff=NEXT, **changes):
    found = UpcomingCandidate(
        number, "39", "regular_season", "NS", False, kickoff, home, away, "A", "B"
    )
    return replace(found, **changes)


def inputs(weeks=30, *, competition="39", extra=(), candidates=None):
    """Four teams with two matches a week for `weeks`, and a match tomorrow.

    An extra match is (number, home, away, kickoff, {team: players}).
    """
    current, revisions, sheets = [], [], []

    def add(number, home, away, kickoff, players=None):
        row, revision = fixture_rows(number, home, away, kickoff, competition)
        current.append(row)
        revisions.append(revision)
        if kickoff < NOW:
            for team in (home, away):
                sheets.extend(
                    sheet_rows(number, team, kickoff, (players or {}).get(team))
                )

    for week in range(weeks):
        kickoff = NOW - timedelta(weeks=weeks - week)
        for n, (home, away) in enumerate(PAIRS[2 * (week % 2) :][:2]):
            add(week * 2 + n, home, away, kickoff)
    for match in extra:
        add(*match)
    add(AHEAD, 1, 2, NEXT)
    return CardInputs(
        instant=NOW,
        revisions=revisions,
        current=current,
        sheets=sheets,
        candidates=[candidate()] if candidates is None else candidates,
    )


def only(found):
    [row] = upcoming.compute(found, code_revision="abc").rows
    return row


def with_match(found, number, home, away, kickoff, **changes):
    current, revision = fixture_rows(number, home, away, kickoff)
    return replace(
        found,
        current=[*found.current, current],
        revisions=[*found.revisions, revision | changes],
    )


def test_a_forecast_per_team_with_the_whole_probable_eleven():
    row = only(inputs())
    assert row.fixture_id == AHEAD and row.version == "c1"
    assert row.computed_at == NOW and row.kickoff_at == NEXT
    assert 0 < row.home.expected_yellows < 5 and row.home.league_mean > 0
    assert 0 <= row.league_red_rate < 1
    assert len(row.home.starters) == len(row.away.starters) == 11
    first, second = row.home.starters[:2]
    assert first.player_id == 101  # the only one booked before
    assert first.probability > second.probability
    assert 0 < first.baseline < 1
    assert row.home.sheet_kickoff_at == NOW - timedelta(weeks=1)
    assert row.warnings == ()
    assert row.trained_team_matches == 120 and len(row.inputs_sha256) == 64
    assert row.trained_through == NOW - timedelta(weeks=1)


def test_nothing_observed_after_the_instant_changes_the_forecast():
    base = inputs()
    later = NOW + timedelta(hours=1)
    when = NOW - timedelta(days=2)
    known = with_match(base, 8000, 1, 3, when)
    sheets = sheet_rows(8000, 1, when, [1, 2, 3])
    changed = replace(
        known, sheets=[*base.sheets, *(dict(r, available_at=later) for r in sheets)]
    )
    assert only(changed).home.starters == only(base).home.starters
    assert only(changed).home.sheet_kickoff_at == NOW - timedelta(weeks=1)
    unknown = with_match(base, 8000, 1, 3, NOW - timedelta(hours=2), available_at=later)
    unknown = replace(unknown, sheets=[*base.sheets, *sheet_rows(8000, 1, when)])
    assert only(unknown).inputs_sha256 == only(base).inputs_sha256


def test_mixed_identities_are_not_listed():
    when = NOW - timedelta(days=3)
    # Player 101 also plays for team 3 the same day as for team 1.
    extra = [
        (8000, 1, 4, when),
        (8001, 3, 2, when + timedelta(hours=2), {3: [101]}),
    ]
    row = only(inputs(extra=extra))
    assert 101 not in {s.player_id for s in row.home.starters}
    assert len(row.home.starters) == 10


def test_a_player_in_both_elevens_stays_with_the_newer_sheet():
    moved = {2: [105, *range(201, 211)]}
    row = only(inputs(extra=[(8000, 2, 3, NOW - timedelta(days=3), moved)]))
    assert 105 in {s.player_id for s in row.away.starters}
    assert 105 not in {s.player_id for s in row.home.starters}


def test_an_older_sheet_than_the_last_finished_match_is_warned():
    found = with_match(inputs(), 8000, 1, 3, NOW - timedelta(days=3))
    row = only(found)
    assert row.warnings == ("stale_sheets",)
    assert row.home.sheet_kickoff_at == NOW - timedelta(weeks=1)


def test_little_history_and_ligue_1_are_warned():
    assert only(inputs(weeks=8)).warnings == ("low_history",)
    found = inputs(competition="61", candidates=[candidate(league="61")])
    assert only(found).warnings == ("ligue1_inconclusive",)


def test_a_promoted_team_uses_the_league_mean_and_has_no_eleven():
    base = inputs(candidates=[candidate(AHEAD + 1, away=7)])
    row = only(with_match(base, AHEAD + 1, 1, 7, NEXT))
    assert row.away.starters == () and row.away.sheet_kickoff_at is None
    assert row.away.expected_yellows > 0
    assert set(row.warnings) == {"low_history", "no_sheet"}


def test_the_same_matches_are_skipped_as_for_the_results():
    found = inputs(
        candidates=[
            candidate(1, status="PST"),
            candidate(2, kickoff=NOW),
            candidate(3, stage="playoff"),
            candidate(4, has_score=True),
        ]
    )
    result = upcoming.compute(found, code_revision=None)
    assert result.rows == ()
    assert sorted(s.reason for s in result.skipped) == [
        "already_started",
        "has_result",
        "not_regular_season",
        "not_scheduled",
    ]


def test_without_card_data_the_match_is_skipped():
    result = upcoming.compute(inputs(weeks=0), code_revision=None)
    assert result.rows == ()
    assert [s.reason for s in result.skipped] == ["no_card_data"]


def test_the_evaluation_guard_still_refuses_later_seasons():
    found = inputs(weeks=2)
    with pytest.raises(SeasonNotAllowed):
        assemble(found.revisions, found.current, found.sheets)


def test_a_sheet_of_twelve_starters_is_not_an_eleven():
    # The table takes eleven at most: one bad sheet would stop the whole run.
    twelve = {1: [100 + n for n in range(12)]}
    row = only(inputs(extra=[(8000, 1, 3, NOW - timedelta(days=2), twelve)]))
    assert row.home.starters == () and row.home.sheet_fixture_id is None
    assert "no_sheet" in row.warnings
    assert len(row.away.starters) == 11


def test_the_report_leaves_out_what_the_store_refused():
    found = upcoming.compute(inputs(), code_revision=None)
    found = replace(
        found,
        names={
            s.player_id: "N"
            for r in found.rows
            for s in (*r.home.starters, *r.away.starters)
        },
    )
    refused = {AHEAD: "rescheduled"}
    printed = describe_cards_run(found, refused, write=True, zone=UTC)
    assert "A - B: rescheduled" in printed and "amarillas" not in printed
    assert "Guardados: 0 partidos." in printed
    printed = describe_cards_run(found, {}, write=True, zone=UTC)
    assert "amarillas" in printed and "Guardados: 1 partidos." in printed


def test_the_report_says_what_is_missing():
    no_sheet = upcoming.compute(inputs(candidates=[]), code_revision=None)
    printed = describe_cards_run(no_sheet, {}, write=False, zone=UTC)
    assert "No hay partidos que pronosticar" in printed
