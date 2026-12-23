"""Local season file reader over synthetic files."""

import json
from datetime import UTC, datetime

import pytest

from src.adapters.providers.api_football_files import read_season_files

GOOD = {
    "observed_at": "2026-01-10T07:00:00-05:00",
    "results": 1,
    "response": [{"synthetic": True}],
}


def write(directory, name, content):
    text = content if isinstance(content, str) else json.dumps(content)
    (directory / name).write_text(text, encoding="utf-8")


def test_reads_only_season_files_in_name_order(tmp_path):
    write(tmp_path, "fixtures_2_2023.json", GOOD)
    write(tmp_path, "fixtures_1_2022.json", GOOD)
    write(tmp_path, "leagues.json", "[not even json")
    write(tmp_path, "fixtures_notes.json", "x")
    files = list(read_season_files(tmp_path))
    assert [f.name for f in files] == ["fixtures_1_2022.json", "fixtures_2_2023.json"]
    assert files[1].params == {"league": 2, "season": 2023}
    assert files[0].fetched.observed_at == datetime(2026, 1, 10, 12, tzinfo=UTC)
    assert (files[0].fetched.results, files[0].fetched.page_total) == (1, 1)


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        {k: v for k, v in GOOD.items() if k != "observed_at"},
        GOOD | {"observed_at": "yesterday"},
        GOOD | {"observed_at": "2026-01-10T07:00:00"},
        GOOD | {"results": "1"},
        GOOD | {"response": {}},
        '{"observed_at": "2026-01-10T07:00:00Z", "results": 1, "response": [NaN]}',
        '{"observed_at": "2026-01-10T07:00:00Z", "results": 1, "response": [1e400]}',
        '{"observed_at": "2026-01-10T07:00:00Z", "results": 1, "response": [-1e400]}',
        GOOD | {"observed_at": "0001-01-01T00:00:00+05:00"},
    ],
)
def test_unreadable_file_has_no_payload(tmp_path, content):
    write(tmp_path, "fixtures_1_2022.json", content)
    [file] = read_season_files(tmp_path)
    assert file.fetched is None
