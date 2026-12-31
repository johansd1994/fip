"""Downloads against a mock transport. No network."""

import hashlib
import json
import lzma

import httpx
import pytest

from src.adapters.providers.dataset_files import (
    DatasetError,
    decompress,
    download,
    is_intact,
    record_manifest,
)
from src.config.datasets import load_datasets
from src.pipelines.datasets import cli

CONTENT = b"synthetic bytes" * 100
DIGEST = hashlib.sha256(CONTENT).hexdigest()
URL = "https://github.com/o/r/releases/download/v/file.bin"
CDN = "https://release-assets.githubusercontent.com/x"


def fetch(tmp_path, *replies, url=URL, digest=DIGEST, limit=10_000):
    requests = []
    answers = iter(replies)

    def handler(request):
        requests.append(request)
        return next(answers)

    target = tmp_path / "file.bin"
    download(url, target, digest, limit, transport=httpx.MockTransport(handler))
    return target, requests


def moved(location):
    return httpx.Response(302, headers={"location": location})


def test_an_allowed_redirect_is_followed_without_credentials(tmp_path):
    ok = httpx.Response(200, content=CONTENT)
    target, requests = fetch(tmp_path, moved(CDN), ok)
    assert target.read_bytes() == CONTENT and is_intact(target, DIGEST)
    assert [str(r.url) for r in requests] == [URL, CDN]
    assert all("authorization" not in r.headers for r in requests)


@pytest.mark.parametrize(
    "replies, url, digest, limit",
    [
        ([], "http://github.com/x", DIGEST, 10_000),
        ([], "https://evil.example/x", DIGEST, 10_000),
        ([moved("https://evil.example/x")], URL, DIGEST, 10_000),
        ([moved("http://github.com/x")], URL, DIGEST, 10_000),
        ([moved(URL)] * 6, URL, DIGEST, 10_000),
        ([httpx.Response(302)], URL, DIGEST, 10_000),
        ([moved("https://[bad")], URL, DIGEST, 10_000),
        ([httpx.Response(404)], URL, DIGEST, 10_000),
        ([httpx.Response(200, content=CONTENT)], URL, "0" * 64, 10_000),
        ([httpx.Response(200, content=CONTENT)], URL, DIGEST, 100),
    ],
)
def test_a_refused_download_leaves_no_file(tmp_path, replies, url, digest, limit):
    with pytest.raises(DatasetError):
        fetch(tmp_path, *replies, url=url, digest=digest, limit=limit)
    assert list(tmp_path.iterdir()) == []


def test_decompression_is_capped(tmp_path):
    packed = tmp_path / "a.xz"
    packed.write_bytes(lzma.compress(CONTENT))
    decompress(packed, tmp_path / "a", 10_000)
    assert (tmp_path / "a").read_bytes() == CONTENT
    for bad in (100,):
        with pytest.raises(DatasetError):
            decompress(packed, tmp_path / "b", bad)
    packed.write_bytes(lzma.compress(CONTENT)[:30])  # cut short
    with pytest.raises(DatasetError):
        decompress(packed, tmp_path / "b", 10_000)
    assert not (tmp_path / "b").exists()


def test_the_manifest_says_where_each_file_came_from(tmp_path):
    record_manifest(tmp_path, "source", "v1", "file.bin", DIGEST)
    [entry] = json.loads((tmp_path / "manifest.json").read_text())["files"]
    assert (entry["source"], entry["version"], entry["sha256"]) == (
        "source",
        "v1",
        DIGEST,
    )
    assert entry["downloaded_at"]


def test_the_pinned_datasets_load():
    pinned = load_datasets()
    assert len(pinned.eleven_footy.files) == 7
    assert [f.competition for f in pinned.openfootball.files] == [
        "PL",
        "LL",
        "SA",
        "BL",
        "L1",
    ]
    assert pinned.leagues["CLQ"] == 2
    assert pinned.teams == {
        "10": 175,
        "758": 1660,
        "35": 2273,
        "34": 2249,
        "142": 700,
        "257": 3345,
    }
    assert all(len(f.sha256) == 64 for f in pinned.eleven_footy.files)


def test_the_download_command_fetches_what_is_pinned(tmp_path, capsys):
    config = tmp_path / "datasets.yaml"
    pinned = f"files: {{a.bin: {{sha256: {DIGEST}}}}}}}"
    url = "url: 'https://github.com/{version}/{name}'"
    config.write_text(
        f"eleven_footy: {{version: v1, {url}, {pinned}\n"
        f"openfootball: {{version: null, {url}, {pinned}\n"
        "leagues: {PL: 39}\n",
        encoding="utf-8",
    )
    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=CONTENT))

    def run():
        return cli.main(
            ["download"], config=config, external=tmp_path, transport=transport
        )

    assert run() == 2  # openfootball is not pinned yet
    assert (tmp_path / "eleven_footy/v1/a.bin").read_bytes() == CONTENT
    assert "openfootball" in capsys.readouterr().err
    run()
    assert "ya estaba verificado" in capsys.readouterr().out


def two_files(tmp_path):
    config = tmp_path / "datasets.yaml"
    url = "url: 'https://github.com/{version}/{name}'"
    files = f"files: {{a.bin: {{sha256: {DIGEST}}}, b.bin: {{sha256: {DIGEST}}}}}}}"
    config.write_text(
        f"eleven_footy: {{version: v1, {url}, {files}\n"
        f"openfootball: {{version: c1, {url}, {files}\n"
        "leagues: {PL: 39}\n",
        encoding="utf-8",
    )
    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=CONTENT))
    return lambda: cli.main(
        ["download"], config=config, external=tmp_path, transport=transport
    )


def test_a_file_that_cannot_be_written_fails_and_the_rest_go_on(tmp_path, capsys):
    run = two_files(tmp_path)
    (tmp_path / "eleven_footy/v1/a.bin").mkdir(parents=True)
    assert run() == 1
    printed = capsys.readouterr()
    assert "a.bin: no se pudo descargar" in printed.err
    assert "Configuración" not in printed.err and "datasets.yaml" not in printed.err
    assert (tmp_path / "eleven_footy/v1/b.bin").read_bytes() == CONTENT
    assert (tmp_path / "openfootball/c1/a.bin").read_bytes() == CONTENT


def test_an_intact_file_gets_its_missing_manifest_entry_once(tmp_path):
    run = two_files(tmp_path)
    directory = tmp_path / "eleven_footy/v1"
    directory.mkdir(parents=True)
    (directory / "a.bin").write_bytes(CONTENT)  # an interrupted run left it

    def entries():
        found = json.loads((directory / "manifest.json").read_text())["files"]
        return {f["name"]: f for f in found}

    assert run() == 0
    first = entries()
    assert sorted(first) == ["a.bin", "b.bin"] and first["a.bin"]["sha256"] == DIGEST
    assert run() == 0
    assert entries() == first


@pytest.mark.parametrize(
    "damaged",
    [
        '{"files": [1]}',
        '{"files": [{"source": "x"}]}',
        '{"files": [{"name": 3}]}',
        '{"files": {"a.bin": {}}}',
        '{"files": ""}',
    ],
)
def test_a_damaged_manifest_is_reported_and_left_alone(tmp_path, capsys, damaged):
    run = two_files(tmp_path)
    directory = tmp_path / "eleven_footy/v1"
    directory.mkdir(parents=True)
    (directory / "manifest.json").write_text(damaged, encoding="utf-8")
    assert run() == 1
    assert "manifest.json no se puede leer" in capsys.readouterr().err
    assert (directory / "manifest.json").read_text(encoding="utf-8") == damaged
    assert (tmp_path / "openfootball/c1/a.bin").read_bytes() == CONTENT
