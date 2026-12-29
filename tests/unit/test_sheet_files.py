"""Readers of player sheets and their download. Synthetic data, no network."""

import json

from src.adapters.providers.eleven_footy import read_sheet_details
from src.pipelines.datasets import cli
from tests.eleven_rows import database, line, match, sheet_tables
from tests.matchday_rows import (
    COMMIT,
    FOLDERS,
    config_text,
    csv_bytes,
    result,
    server,
)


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
