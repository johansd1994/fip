"""API-Football fixture rows to normalised fixtures. All data is synthetic."""

from datetime import UTC, datetime

import pytest

from src.adapters.providers.api_football_fixtures import ApiFootballFixtureParser
from src.domain.fixtures import Score, Stage, normalise_name
from tests.fixture_rows import PARAMS, fixture_row

parser = ApiFootballFixtureParser()


def parse(*rows, params=PARAMS, results=None):
    results = len(rows) if results is None else results
    return parser.parse(list(rows), params, results)


def one(row):
    batch = parse(row)
    assert batch.rejected == ()
    [fixture] = batch.fixtures
    return fixture


def rejection(row):
    batch = parse(row)
    assert batch.fixtures == ()
    [rejected] = batch.rejected
    assert rejected.row_index == 0
    return rejected.rule_id, rejected.reason


def test_a_finished_row_is_normalised_in_utc():
    fixture = one(fixture_row(kickoff="2024-08-17T16:30:00+02:00"))
    assert fixture.external_id == "1000"
    assert (fixture.league.external_id, fixture.season_label) == ("39", "2024")
    assert (fixture.home.external_id, fixture.away.external_id) == ("1", "2")
    assert fixture.kickoff_at == datetime(2024, 8, 17, 14, 30, tzinfo=UTC)
    assert fixture.status == "FT"
    assert fixture.round == "Regular Season - 1"
    assert fixture.stage is Stage.REGULAR_SEASON
    assert (fixture.venue.external_id, fixture.venue.name) == ("500", "Ground 500")
    assert fixture.regulation == Score(2, 1)
    assert fixture.extra_time == Score(None, None)
    assert fixture.penalties == Score(None, None)


@pytest.mark.parametrize("status", ["AET", "PEN"])
def test_extra_time_and_penalties_stay_separate_from_90_minutes(status):
    fixture = one(
        fixture_row(
            status=status,
            goals=(3, 2),
            fulltime=(1, 1),
            extratime=(2, 1),
            penalty=(4, 3) if status == "PEN" else (None, None),
        )
    )
    assert fixture.regulation == Score(1, 1)
    assert fixture.extra_time == Score(2, 1)
    expected = Score(4, 3) if status == "PEN" else Score(None, None)
    assert fixture.penalties == expected


def test_unfinished_fixtures_keep_unknown_scores_and_zero_stays_zero():
    pending = one(fixture_row(status="NS", goals=(None, None), fulltime=(None, None)))
    assert pending.regulation == Score(None, None)
    assert one(fixture_row(fulltime=(0, 0))).regulation == Score(0, 0)


@pytest.mark.parametrize(
    "venue", [{"id": None, "name": "Somewhere", "city": "X"}, None]
)
def test_missing_venue_is_not_an_error(venue):
    row = fixture_row()
    row["fixture"]["venue"] = venue
    assert one(row).venue is None


@pytest.mark.parametrize(
    "name,stage",
    [
        ("Regular Season - 38", Stage.REGULAR_SEASON),
        ("Relegation Round", Stage.RELEGATION),
        ("Relegation Decider", Stage.RELEGATION),
        ("Preliminary Round", Stage.QUALIFYING),
        ("1st Qualifying Round", Stage.QUALIFYING),
        ("2nd Qualifying Round", Stage.QUALIFYING),
        ("3rd Qualifying Round", Stage.QUALIFYING),
        ("Play-offs", Stage.QUALIFYING),
        ("Group A", Stage.GROUP),
        ("Group H - 6", Stage.GROUP),
        ("Group Stage - 2", Stage.GROUP),
        ("League Stage - 8", Stage.LEAGUE_PHASE),
        ("Knockout Round Play-offs", Stage.KNOCKOUT),
        ("Round of 16", Stage.KNOCKOUT),
        ("Quarter-finals", Stage.KNOCKOUT),
        ("Semi-finals", Stage.KNOCKOUT),
        ("Final", Stage.KNOCKOUT),
        ("8th Finals", Stage.UNKNOWN),
        ("Group Z", Stage.UNKNOWN),
    ],
)
def test_round_names_map_to_stages(name, stage):
    batch = parse(fixture_row(round_name=name))
    assert batch.fixtures[0].stage is stage
    warned = [w.rule_id for w in batch.warnings]
    assert warned == (["DQ_STAGE"] if stage is Stage.UNKNOWN else [])


def change(path, value):
    row = fixture_row()
    target = row
    for key in path[:-1]:
        target = target[key]
    if value is DELETE:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return row


DELETE = object()


@pytest.mark.parametrize(
    "path,value,rule",
    [
        (("fixture", "id"), DELETE, "DQ01"),
        (("fixture", "id"), None, "DQ01"),
        (("fixture", "id"), "1000", "DQ03"),
        (("fixture", "id"), True, "DQ03"),
        (("fixture", "date"), DELETE, "DQ01"),
        (("fixture", "date"), "yesterday", "DQ03"),
        (("fixture", "date"), "2024-08-17T16:30:00", "DQ03"),
        (("fixture", "status"), DELETE, "DQ01"),
        (("teams", "home", "name"), "  ", "DQ01"),
        (("teams", "home", "name"), 7, "DQ03"),
        (("teams", "away", "id"), 1, "DQ01"),
        (("league", "round"), None, "DQ01"),
        (("league", "id"), 140, "DQ01"),
        (("league", "season"), 2023, "DQ01"),
        (("score",), DELETE, "DQ01"),
        (("score", "fulltime", "home"), -1, "DQ02"),
        (("score", "fulltime", "home"), "2", "DQ03"),
        (("score", "fulltime", "home"), 2.5, "DQ03"),
        (("score", "fulltime", "home"), None, "DQ02"),
        (("score", "extratime"), {"home": -1, "away": 0}, "DQ02"),
        (("score", "penalty"), {"home": 1, "away": None}, "DQ02"),
        (("fixture", "venue", "city"), 3, "DQ03"),
        (("teams", "home", "name"), "x" * 201, "DQ03"),
        (("fixture", "id"), 10**30, "DQ03"),
    ],
)
def test_invalid_rows_are_rejected_with_a_rule(path, value, rule):
    assert rejection(change(path, value))[0] == rule


def test_reasons_name_fields_and_never_carry_provider_values():
    rule, reason = rejection(change(("fixture", "date"), "SECRET-TEXT"))
    assert "fixture.date" in reason and "SECRET-TEXT" not in reason


def test_a_finished_fixture_needs_a_90_minute_score():
    row = fixture_row(fulltime=(None, None))
    assert rejection(row)[0] == "DQ02"


def test_penalties_missing_after_pen_is_only_a_warning():
    batch = parse(fixture_row(status="PEN", fulltime=(1, 1), goals=(1, 1)))
    assert len(batch.fixtures) == 1
    assert [w.rule_id for w in batch.warnings] == ["DQ_PENALTIES"]


def test_valid_rows_survive_invalid_ones_and_repeats_are_rejected():
    batch = parse(
        fixture_row(), "not a row", fixture_row(), fixture_row(fixture_id=1001)
    )
    assert [f.external_id for f in batch.fixtures] == ["1000", "1001"]
    assert [(r.row_index, r.rule_id) for r in batch.rejected] == [
        (1, "DQ03"),
        (2, "DQ01"),
    ]


@pytest.mark.parametrize(
    "response,params,results",
    [
        ({}, PARAMS, 0),
        ([], PARAMS, 0),
        ([fixture_row()], PARAMS, 2),
        ([fixture_row()], {"league": 39}, 1),
        ([fixture_row()], {"league": "39", "season": 2024}, 1),
    ],
)
def test_an_invalid_envelope_rejects_the_whole_payload(response, params, results):
    batch = parser.parse(response, params, results)
    assert batch.fixtures == ()
    [rejected] = batch.rejected
    assert (rejected.row_index, rejected.rule_id) == (None, "DQ03")
    assert batch.row_count == 1


def test_names_are_compared_without_case_or_accents():
    assert normalise_name("  Atlético   MADRID ") == normalise_name("atletico madrid")
    assert normalise_name("Bayern München") != normalise_name("Bayern Munich")
