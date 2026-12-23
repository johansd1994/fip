"""Importing injury and match detail files. All data is synthetic."""

import json
from uuid import uuid4

import pytest

from src.adapters.providers.api_football_files import read_season_files
from src.application.ingest_seasons import import_seasons
from tests.detail_rows import event, injury, lineup
from tests.fixture_rows import fixture_row


class Store:
    def __init__(self):
        self.saved = []
        self.state = None

    def start_run(self, *args):
        return uuid4()

    def finish_run(self, run_id, state, *args):
        self.state = state

    def save(self, run_id, payload):
        self.saved.append((payload.endpoint, dict(payload.params), payload.results))
        return True


def write(directory, name, response, results=None):
    body = {
        "observed_at": "2026-01-10T12:00:00+00:00",
        "results": len(response) if results is None else results,
        "response": response,
    }
    (directory / name).write_text(json.dumps(body), encoding="utf-8")


def run(directory):
    store = Store()
    report = import_seasons(
        store, "api_football", "fixtures", read_season_files(directory), "x"
    )
    return store, report


def test_each_kind_of_file_is_stored_under_its_endpoint(tmp_path):
    write(tmp_path, "fixtures_39_2024.json", [fixture_row()])
    write(tmp_path, "injuries_39_2024.json", [injury()])
    write(tmp_path, "events_1000.json", [])
    for kind in ("statistics", "lineups", "players"):
        write(tmp_path, f"{kind}_1000.json", [lineup()])
    for ignored in ("leagues.json", "events_x.json", "injuries_39.json"):
        write(tmp_path, ignored, [])
    store, report = run(tmp_path)
    assert report.invalid == ()
    detail = {"fixture": 1000}
    season = {"league": 39, "season": 2024}
    assert sorted(store.saved) == [
        ("fixtures", season, 1),
        ("fixtures/events", detail, 0),
        ("fixtures/lineups", detail, 1),
        ("fixtures/players", detail, 1),
        ("fixtures/statistics", detail, 1),
        ("injuries", season, 1),
    ]


@pytest.mark.parametrize(
    "name,response,results",
    [
        ("injuries_39_2024.json", [injury(league=140)], None),
        ("injuries_39_2024.json", [injury(season=2023)], None),
        ("injuries_39_2024.json", [], None),
        ("injuries_39_2024.json", [injury()], 2),
        ("events_1000.json", [event()], 2),
        ("events_1000.json", ["text"], None),
        ("events_1000.json", [{"time": {}}], None),
        ("lineups_1000.json", [], None),
        ("statistics_1000.json", [{"team": {"id": "1"}}], None),
        ("players_1000.json", [{"team": {"id": 1}, "x": "a\x00b"}], None),
    ],
)
def test_a_bad_file_is_reported_and_not_stored(tmp_path, name, response, results):
    write(tmp_path, name, response, results)
    store, report = run(tmp_path)
    assert report.invalid == (name,) and store.saved == []
    assert store.state.value == "failed"
