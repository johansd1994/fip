"""Readers of player sheets and their download. Synthetic data, no network."""

import json

import pytest

from src.adapters.providers.dataset_files import DatasetError
from src.adapters.providers.eleven_footy import read_sheet_details
from src.adapters.providers.open_matchday import read_appearances
from src.pipelines.datasets import cli
from tests.eleven_rows import database, line, match, sheet_tables
from tests.matchday_rows import (
    COMMIT,
    FOLDERS,
    PLAYER_COLUMNS,
    appearance,
    config_text,
    csv_bytes,
    result,
    server,
)

ROW = appearance("Uno FC", "Dos FC", "2026-09-01", "H", 11, "Ada Uno")


def read(tmp_path, rows, columns=PLAYER_COLUMNS):
    path = tmp_path / "p.csv"
    path.write_bytes(csv_bytes(rows, columns))
    return read_appearances(path)


def test_appearances_keep_the_columns_in_use_and_blank_is_unknown(tmp_path):
    [found] = read(tmp_path, [ROW | {"shots": "", "position": ""}])

    assert found["shots"] is None and found["position"] == ""
    assert found["minutes"] == 90 and found["side"] == "H"
    assert not {"team", "xg", "shots_faced", "gw"} & found.keys()


@pytest.mark.parametrize(
    "change", [{"player_id": "x"}, {"goals": "-1"}, {"side": "X"}, {"date": "1/9"}]
)
def test_a_bad_appearance_refuses_the_file(tmp_path, change):
    with pytest.raises(DatasetError, match="línea 2"):
        read(tmp_path, [ROW | change])


def test_a_missing_player_column_refuses_the_file(tmp_path):
    with pytest.raises(DatasetError, match="side"):
        read(tmp_path, [ROW], [c for c in PLAYER_COLUMNS if c != "side"])


def test_sheets_of_the_seasons_asked_for(tmp_path):
    path = database(tmp_path / "a.db", match(1), match(2, season=2022))
    sheet_tables(
        path,
        [
            line(1, 901, 5, goals=1, shirt=9),
            line(1, 901, 6, started=0, position="SUB"),
            line(1, 901, 7, started=0, came_on=1, minutes_played=None),
            line(2, 901, 5),
        ],
        formations=[(1, 901, "4-4-2")],
    )

    found = read_sheet_details(path, {"2025"})

    assert list(found) == [1]
    starter, unused, substitute = found[1]
    assert starter["formation"] == "4-4-2" and starter["shirt_number"] == 9
    assert starter["appeared"] and starter["goals"] == 1
    assert starter["saves"] is None
    assert unused["position"] is None and not unused["appeared"]
    assert substitute["appeared"] and substitute["minutes"] is None


def test_refresh_pins_the_player_files_with_the_results(tmp_path):
    results = csv_bytes([result("Uno FC", "Dos FC", "2026-09-01", (1, 0))])
    files = {folder: results for folder in FOLDERS}
    files |= {f"{f}/players": b"player_id\n" for f in FOLDERS}
    config = tmp_path / "datasets.yaml"
    pinned = "{version: null, url: u, files: {}}"
    config.write_text(
        f"eleven_footy: {pinned}\nopenfootball: {pinned}\nleagues: {{}}\n"
        + config_text(players=True),
        encoding="utf-8",
    )

    paths = {"config": config, "external": tmp_path}
    assert cli.main(["refresh"], transport=server(files), **paths) == 0

    path = tmp_path / "open_matchday" / COMMIT / "manifest.json"
    entries = json.loads(path.read_text("utf-8"))["files"]
    assert sorted(e["name"] for e in entries) == sorted(
        [f"{f}.csv" for f in FOLDERS] + [f"{f}_players.csv" for f in FOLDERS]
    )
    assert all(len(e["sha256"]) == 64 and e["version"] == COMMIT for e in entries)
