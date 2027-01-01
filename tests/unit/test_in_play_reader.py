"""Reader of 11footy match events. Synthetic rows only."""

import sqlite3
from contextlib import closing

import pytest

from src.adapters.providers.dataset_files import DatasetError
from src.adapters.providers.eleven_footy_events import (
    SeasonNotAllowed,
    read_timelines,
)

HOME, AWAY = 901, 902
_EVENT = (
    "match_id, period, minute, added_minute, kind, detail, team_id, player_id, layer"
)


def goal(minute, team=HOME, kind="goal", period=None, layer="summary", match_id=1):
    period = period or (1 if minute <= 45 else 2)
    return (match_id, period, minute, None, kind, None, team, 1, layer)


def red(minute, player=11, team=HOME, layer="summary", kind="red_card", match_id=1):
    period = None if minute is None else 1 if minute <= 45 else 2
    return (match_id, period, minute, None, kind, None, team, player, layer)


def player(player_id=11, team=HOME, started=1, on=0, off=None, sent=0, minutes=None):
    return (1, team, player_id, started, on, off, minutes, sent)


def database(path, events=(), players=(), seasons=(2015,), score=(0, 0)):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE matches (match_id, season_id, competition_code, status, "
            "home_team_id, away_team_id, home_goals, away_goals)"
        )
        db.execute("CREATE TABLE seasons (season_id, season)")
        db.execute(f"CREATE TABLE match_events ({_EVENT}, sequence INTEGER)")
        db.execute(
            "CREATE TABLE match_players (match_id, team_id, player_id, started, "
            "minute_on, minute_off, minutes_played, sent_off)"
        )
        for index, season in enumerate(seasons, 1):
            db.execute("INSERT INTO seasons VALUES (?, ?)", (season, season))
            db.execute(
                "INSERT INTO matches VALUES (?, ?, 'PL', 'played', ?, ?, ?, ?)",
                (index, season, HOME, AWAY, *score),
            )
        db.executemany("INSERT INTO match_events VALUES (?,?,?,?,?,?,?,?,?, 0)", events)
        db.executemany("INSERT INTO match_players VALUES (?,?,?,?,?,?,?,?)", players)
    return path


def read(tmp_path, events=(), players=(), score=(0, 0)):
    path = database(tmp_path / "a.db", events, players, score=score)
    return read_timelines(path, (2015,))


def only(found):
    assert not found.discarded
    [match] = found.matches
    return match


def test_goals_by_minute_and_side_with_own_and_stoppage_goals(tmp_path):
    events = (
        goal(45, period=1),
        goal(45, AWAY, period=2),  # second half: at least minute 46
        goal(93, AWAY, "own_goal", period=2),  # conceded by the away side
        goal(10, layer="play_by_play"),  # goals come from the summary only
    )
    match = only(read(tmp_path, events, score=(2, 1)))
    assert match.goals == ((45, 0), (46, 1), (90, 0))
    assert (match.season, match.league, match.home) == (2015, "PL", HOME)


def test_a_sending_off_seen_twice_counts_once_with_the_summary_minute(tmp_path):
    events = (
        red(31, layer="play_by_play"),
        red(30),
        red(30, kind="second_yellow_card", layer="play_by_play"),
        red(70, player=12, team=AWAY, layer="play_by_play"),
        red(30, player=None, layer="play_by_play"),  # the same one, unnamed
    )
    players = (player(), player(12, AWAY))
    assert only(read(tmp_path, events, players)).sendings_off == ((30, 0), (70, 1))


@pytest.mark.parametrize(
    "row",
    [
        player(started=0, on=None, off=60, minutes=0),  # on the bench
        player(off=40),  # substituted before it
        player(started=0, on=80),  # came on after it
    ],
)
def test_only_a_player_on_the_pitch_leaves_the_side_short(tmp_path, row):
    found = read(tmp_path, (red(60),), (row,))
    assert only(found).sendings_off == ()
    assert found.ignored == {"sending_off_off_pitch": 1}


def test_the_minute_before_is_how_the_source_records_a_sending_off(tmp_path):
    found = read(tmp_path, (red(60),), (player(off=59),))
    assert only(found).sendings_off == ((60, 0),)


@pytest.mark.parametrize(
    "events, players, score, reason",
    [
        ((goal(5),), (), (0, 0), "goals_do_not_add_up"),
        ((), (), (None, None), "no_score"),
        ((goal(100, period=4),), (), (1, 0), "goal_unusable"),
        ((goal(5, team=999),), (), (1, 0), "goal_unusable"),
        ((red(None),), (player(),), (0, 0), "sending_off_unknown_minute"),
        ((red(5, player=None),), (), (0, 0), "sending_off_unknown_player"),
        ((red(5),), (), (0, 0), "sending_off_unknown_player"),
        ((), (player(sent=1),), (0, 0), "sending_off_without_event"),
        (
            (red(5),),
            (player(started=0, on=None, minutes=30),),
            (0, 0),
            "sheet_contradiction",
        ),
    ],
)
def test_what_cannot_be_known_discards_the_match(
    tmp_path, events, players, score, reason
):
    found = read(tmp_path, events, players, score=score)
    assert found.matches == [] and found.discarded == {1: reason}


def test_only_the_asked_seasons_are_read(tmp_path):
    events = (goal(5), goal(5, match_id=2))
    path = database(tmp_path / "a.db", events, seasons=(2015, 2024), score=(1, 0))
    assert [m.season for m in read_timelines(path, (2015,)).matches] == [2015]
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("season", [2009, 2024, 2025])
def test_seasons_outside_the_design_are_refused(tmp_path, season):
    with pytest.raises(SeasonNotAllowed):
        read_timelines(tmp_path / "missing.db", (2015, season))


def test_a_missing_column_is_refused(tmp_path):
    path = database(tmp_path / "a.db")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("ALTER TABLE match_players DROP COLUMN minute_off")
    with pytest.raises(DatasetError, match="minute_off"):
        read_timelines(path, (2015,))
