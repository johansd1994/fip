"""The Open Matchday reader and refresh. Synthetic data, no network."""

import hashlib
import json

import pytest

from src.adapters.providers.dataset_files import DatasetError
from src.adapters.providers.open_matchday import read_results
from src.config.datasets import load_datasets
from src.pipelines.datasets import cli
from tests.matchday_rows import (
    COLUMNS,
    COMMIT,
    FOLDERS,
    config_text,
    csv_bytes,
    result,
    server,
)

ROW = result("Uno FC", "Dos FC", "2026-09-01", (2, 1))
FILES = {folder: csv_bytes([ROW]) for folder in FOLDERS}


def read(tmp_path, content):
    path = tmp_path / "a.csv"
    path.write_bytes(content)
    return read_results(path)


def test_only_the_columns_in_use_are_read(tmp_path):
    blank = result("Dos FC", "Uno FC", "2026-09-02", (0, 0), time="")
    assert read(tmp_path, csv_bytes([ROW, blank])) == [
        {
            "date": "2026-09-01",
            "time": "15:00",
            "home": "Uno FC",
            "away": "Dos FC",
            "ft_home": 2,
            "ft_away": 1,
            "source": "fixturedl",
        },
        {
            "date": "2026-09-02",
            "time": "",
            "home": "Dos FC",
            "away": "Uno FC",
            "ft_home": 0,
            "ft_away": 0,
            "source": "fixturedl",
        },
    ]


@pytest.mark.parametrize(
    "rows, message",
    [
        ([ROW | {"date": "01/09/2026"}], "línea 2"),
        ([ROW | {"date": "2026-13-01"}], "línea 2"),
        ([ROW | {"time": "25:00"}], "línea 2"),
        ([ROW | {"ft_home": "2.0"}], "línea 2"),
        ([ROW | {"ft_home": ""}], "línea 2"),
        ([ROW | {"ft_result": "D"}], "línea 2"),
        ([ROW | {"home": "x" * 61}], "línea 2"),
        ([ROW | {"away": " "}], "línea 2"),
        ([ROW | {"away": "Uno FC"}], "línea 2"),
        ([ROW, ROW], "línea 3"),
    ],
)
def test_a_bad_row_refuses_the_file(tmp_path, rows, message):
    with pytest.raises(DatasetError, match=message):
        read(tmp_path, csv_bytes(rows))


@pytest.mark.parametrize("missing", ["away", "ft_result", "source"])
def test_a_missing_column_refuses_the_file(tmp_path, missing):
    columns = [c for c in COLUMNS if c != missing]
    with pytest.raises(DatasetError, match=missing):
        read(tmp_path, csv_bytes([ROW], columns))


def test_bytes_that_are_not_text_refuse_the_file(tmp_path):
    with pytest.raises(DatasetError):
        read(tmp_path, csv_bytes([ROW]) + b"\xff\xfe")


def test_the_pinned_source_covers_seven_competitions():
    found = load_datasets().open_matchday
    assert found is not None and found.season == 2026
    assert sorted(found.folders.values()) == [2, 3, 39, 61, 78, 135, 140]


def refresh(tmp_path, transport):
    config = tmp_path / "datasets.yaml"
    pinned = "{version: null, url: u, files: {}}"
    config.write_text(
        f"eleven_footy: {pinned}\nopenfootball: {pinned}\nleagues: {{}}\n"
        + config_text(),
        encoding="utf-8",
    )
    return cli.main(["refresh"], config=config, external=tmp_path, transport=transport)


def manifest(tmp_path, commit=COMMIT):
    path = tmp_path / "open_matchday" / commit / "manifest.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text("utf-8"))["files"]


def test_refresh_downloads_the_latest_commit_once(tmp_path, capsys):
    requests = []
    assert refresh(tmp_path, server(FILES, requests=requests)) == 0
    entries = manifest(tmp_path)
    assert sorted(e["name"] for e in entries) == sorted(f"{f}.csv" for f in FOLDERS)
    for entry in entries:
        content = (tmp_path / "open_matchday" / COMMIT / entry["name"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(content).hexdigest()
        assert entry["version"] == COMMIT and entry["downloaded_at"]
    assert all(COMMIT in str(r.url) for r in requests[1:])
    assert {r.headers["user-agent"] for r in requests} == {"fip-datasets"}
    assert all("authorization" not in r.headers for r in requests)
    requests.clear()
    assert refresh(tmp_path, server(FILES, requests=requests)) == 0
    assert len(requests) == 1 and manifest(tmp_path) == entries
    assert "ya estaba" in capsys.readouterr().out


def test_an_altered_file_is_fetched_again_and_keeps_its_time(tmp_path):
    assert refresh(tmp_path, server(FILES)) == 0
    entries = manifest(tmp_path)
    target = tmp_path / "open_matchday" / COMMIT / entries[0]["name"]
    target.write_bytes(b"altered")
    assert refresh(tmp_path, server(FILES)) == 0
    assert target.read_bytes() != b"altered" and manifest(tmp_path) == entries


def test_a_missing_file_fails_and_records_nothing(tmp_path, capsys):
    first = dict(list(FILES.items())[:1])
    assert refresh(tmp_path, server(first)) == 1
    assert "HTTP 404" in capsys.readouterr().err and manifest(tmp_path) == []


@pytest.mark.parametrize("commit", ["main", "A" * 40, "a" * 39, None])
def test_a_commit_that_is_not_a_hash_is_refused(tmp_path, capsys, commit):
    assert refresh(tmp_path, server(FILES, commit=commit)) == 1
    assert "commit" in capsys.readouterr().err
    assert not (tmp_path / "open_matchday").exists()
