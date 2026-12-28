"""Live and date readers, and the rules of a live state. Synthetic rows only."""

import pytest

from src.adapters.providers.api_football_fixtures import (
    ApiFootballDateFixtureParser,
    ApiFootballFixtureParser,
)
from src.adapters.providers.api_football_live import parse_live
from src.domain.fixtures import Score
from src.domain.live import LiveContent, minute_regressed, score_corrected
from tests.fixture_rows import fixture_row
from tests.live_rows import card, live_row

DATE = {"date": "2027-01-02"}


def only(*rows):
    batch = parse_live(list(rows))
    assert batch.rejected == ()
    [reading] = batch.readings
    return reading


def test_reads_the_state_of_a_live_row():
    reading = only(live_row(status="2H", elapsed=90, extra=3, goals=(2, 1)))
    assert reading.external_id == "1000"
    assert reading.content == LiveContent("2H", 90, 3, Score(2, 1), (0, 0))


def test_red_cards_are_counted_by_side_and_once_per_player():
    events = (
        card(1, 7),
        card(2, 8, "Second Yellow card"),
        card(2, 8),  # the same dismissal reported twice
        card(2, 9),
        card(1, 5, "Yellow Card"),
        {"type": "Goal", "detail": "Normal Goal", "team": {"id": 1}},
    )
    assert only(live_row(events=events)).content.red_cards == (1, 2)


@pytest.mark.parametrize("null", [False, True])
def test_red_cards_are_unknown_without_the_events_array(null):
    row = live_row(events=None)
    if null:
        row["events"] = None
    assert only(row).content.red_cards is None


def test_optional_fields_may_be_missing():
    row = live_row(events=None)
    del row["goals"]
    row["fixture"]["status"] = {"short": "HT"}
    assert only(row).content == LiveContent("HT", None, None, Score(), None)


@pytest.mark.parametrize(
    "path,value",
    [
        (("fixture", "id"), "1000"),
        (("fixture", "status"), "1H"),
        (("league", "id"), "39"),
        (("fixture", "status", "short"), 1),
        (("fixture", "status", "elapsed"), "10"),
        (("fixture", "status", "elapsed"), -1),
        (("fixture", "status", "extra"), True),
        (("goals",), [1, 0]),
        (("goals", "home"), "1"),
        (("goals", "home"), None),  # only one side
        (("events",), {}),
        (("events",), ["card"]),
        (("events",), [card(99, 7)]),  # a team that is not playing
        (("teams", "home", "id"), None),
    ],
)
def test_bad_types_are_rejected_with_a_reason(path, value):
    row = live_row()
    target = row
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    batch = parse_live([row, live_row(1001, home=3, away=4)])
    assert [r.external_id for r in batch.readings] == ["1001"]
    [rejected] = batch.rejected
    assert rejected.row_index == 0 and rejected.rule_id in ("DQ01", "DQ02", "DQ03")


def test_other_competitions_are_ignored_without_a_rejection():
    batch = parse_live([live_row(1, league=900), live_row(2, league=140)])
    assert [r.external_id for r in batch.readings] == ["2"]
    assert batch.rejected == ()


def test_a_repeated_fixture_is_rejected():
    batch = parse_live([live_row(), live_row()])
    assert len(batch.readings) == 1 and batch.rejected[0].rule_id == "DQ01"


@pytest.mark.parametrize("response", [None, {}, "text"])
def test_a_bad_envelope_is_rejected(response):
    batch = parse_live(response)
    assert batch.readings == () and batch.rejected[0].row_index is None


def content(status="2H", elapsed=60, extra=None, goals=(1, 0)):
    return LiveContent(status, elapsed, extra, Score(*goals), None)


@pytest.mark.parametrize(
    "current,expected",
    [
        (content(elapsed=59), True),
        (content(elapsed=60), False),
        (content(elapsed=61), False),
        (content(status="ET", elapsed=59), False),  # another period
        (content(elapsed=None), False),
    ],
)
def test_a_minute_that_goes_back_in_the_same_period(current, expected):
    assert minute_regressed(content(), current) is expected


def test_added_time_counts_only_when_both_report_it():
    before = content(elapsed=90, extra=4)
    assert minute_regressed(before, content(elapsed=90, extra=3))
    assert not minute_regressed(before, content(elapsed=90))


@pytest.mark.parametrize(
    "goals,expected",
    [((0, 0), True), ((1, 0), False), ((2, 0), False), ((None, None), False)],
)
def test_a_disallowed_goal_lowers_the_score(goals, expected):
    assert score_corrected(content(), content(goals=goals)) is expected


def test_the_date_parser_takes_the_season_of_each_row():
    rows = [
        fixture_row(1, season=2026, status="NS", fulltime=(None, None)),
        fixture_row(2, home=3, away=4, league=2, season=2025),
        fixture_row(3, home=5, away=6, league=900),
    ]
    batch = ApiFootballDateFixtureParser().parse(rows, DATE, 3)
    assert batch.rejected == ()
    assert [(f.external_id, f.season_label) for f in batch.fixtures] == [
        ("1", "2026"),
        ("2", "2025"),
    ]
    assert batch.row_indexes == {"1": 0, "2": 1}
    assert batch.row_count == 2


@pytest.mark.parametrize("rows", [[], [fixture_row(3, league=900)]])
def test_a_day_without_allowed_matches_is_not_an_error(rows):
    batch = ApiFootballDateFixtureParser().parse(rows, DATE, len(rows))
    assert (batch.fixtures, batch.rejected) == ((), ())


@pytest.mark.parametrize(
    "response,params,results",
    [({}, DATE, 0), ([], {}, 0), ([fixture_row()], DATE, 2)],
)
def test_the_date_parser_rejects_a_bad_envelope(response, params, results):
    batch = ApiFootballDateFixtureParser().parse(response, params, results)
    assert batch.fixtures == () and batch.rejected[0].row_index is None


def test_the_date_parser_rejects_a_bad_row_and_keeps_the_rest():
    bad = fixture_row(1)
    del bad["league"]["season"]
    rows = [bad, fixture_row(2), "row"]
    batch = ApiFootballDateFixtureParser().parse(rows, DATE, 3)
    assert [f.external_id for f in batch.fixtures] == ["2"]
    assert [r.row_index for r in batch.rejected] == [0, 2]


def test_the_endpoint_names_keep_the_parsers_apart():
    assert ApiFootballDateFixtureParser.endpoint == "fixtures/date"
    assert ApiFootballFixtureParser.endpoint == "fixtures"


def test_the_date_reader_keeps_a_match_in_play_without_a_result():
    row = fixture_row(1000, status="1H", fulltime=(None, None), season=2026)
    batch = ApiFootballDateFixtureParser().parse([row], DATE, 1)
    assert batch.rejected == ()
    [fixture] = batch.fixtures
    assert fixture.status == "1H" and fixture.regulation == Score()
