"""Reader and parser of 11footy, and the openfootball control. Synthetic data."""

import json
import sqlite3
from contextlib import closing
from datetime import date

import pytest

from src.adapters.providers.dataset_files import DatasetError
from src.adapters.providers.eleven_footy import (
    ElevenFootyParser,
    read_matches,
    to_fixture,
)
from src.adapters.providers.openfootball import (
    ControlMatch,
    denied_results,
    read_control,
)
from src.domain.calendar_links import Played, contradictions, link_teams
from src.domain.fixtures import InvalidFixture, Score, Stage
from tests.eleven_rows import database, match


def test_the_reader_groups_from_2022_and_changes_nothing(tmp_path):
    rows = (match(1), match(2, season=2021), match(3, code="CLQ", season=2022))
    path = database(tmp_path / "a.db", *rows)
    before = path.read_bytes()
    found = read_matches(path)
    assert sorted(found) == [("CLQ", 2022), ("PL", 2025)]
    assert found["PL", 2025] == [match(1)]
    assert path.read_bytes() == before and list(tmp_path.iterdir()) == [path]


def test_a_missing_column_is_refused(tmp_path):
    path = database(tmp_path / "a.db", match(), drop="extra_time_played")
    with pytest.raises(DatasetError, match="extra_time_played"):
        read_matches(path)


def scores(fixture):
    pairs = (fixture.regulation, fixture.extra_time, fixture.penalties)
    return [(s.home, s.away) for s in pairs]


NONE = (None, None)
EXTRA = {
    "extra_time_played": 1,
    "home_goals": 3,
    "away_goals": 2,
    "home_goals_regular_time": 2,
    "away_goals_regular_time": 2,
}


@pytest.mark.parametrize(
    "values, status, expected",
    [
        ({}, "FT", [(2, 1), NONE, NONE]),
        (EXTRA, "AET", [(2, 2), (1, 0), NONE]),
        (
            EXTRA | {"shootout_home_goals": 4, "shootout_away_goals": 3},
            "PEN",
            [(2, 2), (1, 0), (4, 3)],
        ),
        (
            {
                "status": "awarded",
                "home_goals": 0,
                "away_goals": 2,
                "home_goals_on_pitch": 1,
                "away_goals_on_pitch": 1,
            },
            "FT",
            [(1, 1), NONE, NONE],
        ),
        ({"status": "awarded"}, "AWD", [NONE, NONE, NONE]),
        ({"status": "scheduled"}, "NS", [NONE, NONE, NONE]),
        ({"status": "suspended"}, "SUSP", [NONE, NONE, NONE]),
    ],
)
def test_statuses_and_scores(values, status, expected):
    fixture = to_fixture(match(**values))
    assert (fixture.status, scores(fixture)) == (status, expected)


@pytest.mark.parametrize(
    "code, stage, expected",
    [
        ("PL", None, Stage.REGULAR_SEASON),
        ("SA", "play-off", Stage.RELEGATION),
        ("CLQ", "playoff round", Stage.QUALIFYING),
        ("CL", "group stage", Stage.GROUP),
        ("EL", "league phase", Stage.LEAGUE_PHASE),
        ("CL", "knockout round playoffs", Stage.KNOCKOUT),
        ("CL", "final", Stage.KNOCKOUT),
        ("CL", "new thing", Stage.UNKNOWN),
    ],
)
def test_stages(code, stage, expected):
    assert to_fixture(match(code=code, stage=stage)).stage is expected


@pytest.mark.parametrize(
    "values",
    [
        {"extra_time_played": 1},
        {"home_goals": None, "away_goals": None},
        EXTRA | {"home_goals": 1},
        {"status": "who knows"},
        {"kickoff_utc": "2025-08-17"},
    ],
)
def test_unusable_rows_are_rejected(values):
    with pytest.raises(InvalidFixture):
        to_fixture(match(**values))


def test_the_batch_warns_rejects_and_skips_the_evaluated_seasons():
    rows = [
        match(1, status="scheduled"),
        match(2, extra_time_played=1),
        match(3),
        match(4),
    ]
    parser = ElevenFootyParser(contradicted={"4"})
    batch = parser.parse(rows, {"season": 2025}, 4)
    assert [f.external_id for f in batch.fixtures] == ["1", "3"]
    assert [r.rule_id for r in batch.rejected] == ["DQ02", "DQ_CONTROL"]
    assert [w.rule_id for w in batch.warnings] == ["DQ_UNPLAYED_SCORE"]
    old = parser.parse([match(season=2024)], {"season": 2024}, 1)
    assert (old.fixtures, old.rejected, old.row_count) == ((), (), 0)


def test_openfootball_reads_both_score_shapes(tmp_path):
    common = {"date": "2025-08-15", "team1": "A FC", "team2": "B FC"}
    path = tmp_path / "en.json"
    matches = [
        common | {"score": {"ft": [4, 2], "ht": [1, 0]}},
        common | {"score": [0, 0]},
        common | {"status": "canceled"},
    ]
    path.write_text(json.dumps({"matches": matches}), encoding="utf-8")
    found = read_control(path, "PL")
    assert [(m.score, m.canceled) for m in found] == [
        (Score(4, 2), False),
        (Score(0, 0), False),
        (Score(), True),
    ]
    assert found[0].day == date(2025, 8, 15) and found[0].home == "A FC"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(DatasetError):
        read_control(path, "PL")


def test_teams_are_linked_by_calendar_one_to_one():
    source = [Played("a", "b", 1), Played("b", "a", 2), Played("c", "d", 3)]
    stored = [Played(1, 2, 1), Played(2, 1, 2), Played(3, 4, 3), Played(5, 6, 3)]
    found = link_teams(source, stored, {}, {})
    assert {k: v.team for k, v in found.items()} == {"a": 1, "b": 2}
    assert (found["a"].confirmed, found["a"].matches) == (2, 2)
    # Two matches sharing a slot: only the names can tell them apart.
    source = [Played("c", "d", 3), Played("c", "d", 4)]
    stored = [
        Played(3, 4, 3),
        Played(5, 6, 3),
        Played(3, 4, 4),
        Played(5, 6, 4),
    ]
    assert link_teams(source, stored, {}, {}) == {}
    named = link_teams(source, stored, {"c": "uno"}, {5: {"uno"}})
    assert {k: v.team for k, v in named.items()} == {"c": 5}


def test_contradictions_quarantine_the_match():
    day = date(2025, 9, 1)

    def played(key, score, on=day, canceled=False):
        return (key, "a", "b" + key, on, Score(*score), canceled)

    ours = [played(k, (1, 0)) for k in "12345"]
    theirs = [
        played("1", (1, 0)),
        played("2", (2, 0)),
        played("3", (None, None), canceled=True),
        played("4", (1, 0), on=date(2025, 9, 20)),
        played("5", (None, None)),
    ]
    assert contradictions(ours, theirs) == {"2", "3", "4"}


def test_the_control_checks_the_regular_season_of_what_it_covers():
    def ours(number, home, away, **values):
        kickoff = f"2025-09-{number:02d}T14:00:00Z"
        return match(number, home=home, away=away, kickoff_utc=kickoff, **values)

    pairs = [(901, 902), (902, 901), (901, 903), (903, 901), (902, 903), (903, 902)]
    rows = [
        ours(n, home, away, home_goals=n, away_goals=0)
        for n, (home, away) in enumerate(pairs, start=1)
    ]
    # A play-off between a pair of the league, and matches outside the filters.
    playoff = ours(20, 901, 902, stage="play-off")
    matches = {
        ("PL", 2025): [*rows, playoff],
        ("PL", 2024): [ours(21, 901, 902, season=2024)],
        ("CL", 2025): [ours(22, 901, 902, code="CL", stage="final")],
    }

    def control(n, score, canceled=False):
        home, away = pairs[n - 1]
        day = date(2025, 9, n)
        names = f"Otro {home}", f"Otro {away}"
        return ControlMatch("PL", day, *names, Score(*score), canceled)

    theirs = [
        control(1, (1, 0)),
        control(2, (2, 0)),
        control(3, (3, 0)),
        control(4, (4, 0)),
        control(5, (9, 9)),  # denies the fifth
        control(6, (None, None)),  # says nothing
    ]
    denied, unchecked = denied_results(matches, theirs, "2025")
    assert denied == {"5"}
    assert unchecked == 2  # the sixth and the play-off
    canceled = [*theirs[:5], control(6, (None, None), canceled=True)]
    assert denied_results(matches, canceled, "2025") == ({"5", "6"}, 1)


@pytest.mark.parametrize(
    "damage",
    [
        "DELETE FROM teams WHERE team_id = 902",
        "DELETE FROM competitions",
        "DELETE FROM seasons",
        "INSERT INTO teams VALUES (NULL, 'x'); UPDATE matches SET season_id = 9",
    ],
)
def test_a_match_the_joins_would_drop_is_refused(tmp_path, damage):
    path = database(tmp_path / "a.db", match())
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(damage)
    with pytest.raises(DatasetError, match="a.db"):
        read_matches(path)
