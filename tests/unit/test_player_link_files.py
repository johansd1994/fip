"""Team sheets and player names of synthetic 11footy files."""

import sqlite3

import pytest

from src.adapters.providers.dataset_files import DatasetError
from src.adapters.providers.eleven_footy import read_players, read_sheets
from src.config.datasets import load_datasets
from src.config.settings import Settings
from src.pipelines.datasets import cli
from tests.eleven_rows import database, match, players_database, sheets_table


def test_sheets_are_read_for_the_wanted_seasons_only(tmp_path):
    path = database(tmp_path / "pl.db", match(1, season=2024), match(2, season=2025))
    sheets_table(path, (1, 901, 100, 1, 90, None), (2, 901, 100, 0, None, 46))
    found = read_sheets(path, {"2024"})
    assert [(s.match_id, s.season, s.team_id, s.player_id) for s in found] == [
        (1, "2024", 901, 100)
    ]
    assert found[0].started and found[0].minutes == 90


def test_names_and_merges_are_read(tmp_path):
    path = players_database(
        tmp_path / "players.db",
        [(100, "Alan Adams", "A. Adams"), (101, "Bo Brown", None)],
        merges=[(99, 100)],
    )
    names, merges = read_players(path, {99})
    assert merges == {99: 100} and names == {100: ("Alan Adams", "A. Adams")}


@pytest.mark.parametrize("name", [None, " "])
def test_a_sheet_player_without_a_name_is_refused(tmp_path, name):
    path = players_database(tmp_path / "players.db", [(100, name, None)])
    with pytest.raises(DatasetError, match="1 jugador"):
        read_players(path, {100})


def test_a_sheet_player_the_file_does_not_know_is_refused(tmp_path):
    path = players_database(tmp_path / "players.db", [(100, "Alan Adams", None)])
    with pytest.raises(DatasetError, match="1 jugador"):
        read_players(path, {100, 7})


def test_a_missing_column_is_refused(tmp_path):
    path = tmp_path / "players.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE players (player_id)")
    db.close()
    with pytest.raises(DatasetError, match="faltan columnas"):
        read_players(path, set())


@pytest.mark.parametrize("size", ["-1", "0", "x"])
def test_the_sample_needs_at_least_one_link(size, capsys):
    with pytest.raises(SystemExit):
        cli.main(["link-players", "--sample", size])
    assert "--sample" in capsys.readouterr().err


def test_an_unusable_output_is_refused_before_the_work(tmp_path, capsys):
    args = ["link-players", "--output", str(tmp_path)]
    settings = Settings(
        _env_file=None, database_url="postgresql+psycopg://x:x@127.0.0.1:1/x"
    )
    assert cli.main(args, settings=settings, external=tmp_path) == 1
    assert "no se puede escribir" in capsys.readouterr().err


def test_the_players_file_is_pinned():
    pinned = load_datasets().eleven_footy
    assert pinned.players is not None and pinned.players.name == "players.db.xz"
    assert pinned.players in pinned.downloads and len(pinned.files) == 7
