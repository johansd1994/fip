"""StatsBomb reader tests. Every payload, team and player here is synthetic."""

import hashlib
import json
import os
from datetime import UTC, datetime

import httpx
import pytest

from src.adapters.providers.statsbomb import StatsBombReader
from src.application.errors import (
    ProviderConfigError,
    ProviderContractError,
    ProviderHTTPError,
    ProviderUnavailable,
    SnapshotFieldError,
    SnapshotIntegrityError,
)

COMMIT = "0123456789abcdef0123456789abcdef01234567"  # synthetic
NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
BASE = f"https://raw.githubusercontent.com/hudl/open-data/{COMMIT}/"

COMPETITION = {
    "competition_id": 1,
    "season_id": 2,
    "competition_name": "Synthetic League",
    "season_name": "2099",
    "country_name": "Nowhere",
    "invented_extra": {"ignored": True},
}
MATCH = {
    "match_id": 10,
    "match_date": "2099-01-01",
    "competition": {"competition_id": 1},
    "season": {"season_id": 2},
    "home_team": {"home_team_id": 100, "home_team_name": "Synthetic Otters"},
    "away_team": {"away_team_id": 200, "away_team_name": "Synthetic Herons"},
}


def event(index, type_name, **extra):
    return {
        "id": f"synthetic-{index}",
        "index": index,
        "period": 1,
        "timestamp": "00:00:01.000",
        "minute": 0,
        "second": 1,
        "type": {"id": 1, "name": type_name},
        "team": {"id": 100, "name": "Synthetic Otters"},
        **extra,
    }


PLAYER = {"id": 7, "name": "Test Player One"}
EVENTS = [
    event(1, "Starting XI"),
    event(
        2,
        "Pass",
        player=PLAYER,
        location=[60.0, 40],
        **{
            "pass": {
                "recipient": {"id": 8, "name": "Test Player Two"},
                "end_location": [70, 45.5],
            }
        },
    ),
    event(
        3,
        "Pass",
        **{"pass": {"end_location": [80, 10], "outcome": {"name": "Incomplete"}}},
    ),
    event(4, "Shot", location=[110, 40], shot={"statsbomb_xg": 0, "end_location": []}),
    event(5, "Shot", shot={}),
]
LINEUPS = [
    {
        "team_id": 100,
        "team_name": "Synthetic Otters",
        "lineup": [
            {"player_id": 7, "player_name": "Test Player One", "jersey_number": 9},
            {
                "player_id": 8,
                "player_name": "Test Player Two",
                "player_nickname": None,
            },
        ],
    }
]


def body(payload):
    # Odd spacing and CRLF prove files are stored byte for byte.
    return json.dumps(payload, indent=3).replace("\n", "\r\n").encode()


def reply(payload, status=200, headers=None):
    return httpx.Response(status, content=body(payload), headers=headers)


def make(tmp_path, *replies, commit=COMMIT, sleeps=None):
    requests: list[httpx.Request] = []
    queue = list(replies)

    def handler(request):
        requests.append(request)
        item = queue.pop(0)
        if isinstance(item, type) and issubclass(item, Exception):
            raise item("synthetic failure", request=request)
        return item

    reader = StatsBombReader(
        commit=commit,
        root=tmp_path,
        transport=httpx.MockTransport(handler),
        clock=lambda: NOW,
        sleep=(sleeps if sleeps is not None else []).append,
    )
    return reader, requests


def stored_files(tmp_path):
    return sorted(
        p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()
    )


def manifest(tmp_path):
    return json.loads((tmp_path / COMMIT / "manifest.json").read_bytes())


def test_competitions_are_parsed_stored_and_recorded(tmp_path):
    reader, requests = make(tmp_path, reply([COMPETITION]))
    (competition,) = reader.competitions()
    assert (competition.competition_id, competition.season_id) == (1, 2)
    assert competition.competition_name == "Synthetic League"
    assert competition.gender is None
    assert str(requests[0].url) == f"{BASE}data/competitions.json"
    raw = body([COMPETITION])
    assert (tmp_path / COMMIT / "data" / "competitions.json").read_bytes() == raw
    assert manifest(tmp_path)["files"]["data/competitions.json"] == {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size": len(raw),
        "fetched_at": NOW.isoformat(),
        "url": f"{BASE}data/competitions.json",
    }


def test_matches_events_and_lineups(tmp_path):
    reader, requests = make(tmp_path, reply([MATCH]), reply(EVENTS), reply(LINEUPS))
    (match,) = reader.matches(1, 2)
    assert (match.match_id, match.home_team.name) == (10, "Synthetic Otters")
    assert match.away_team.team_id == 200
    assert (match.home_score, match.away_score, match.kick_off) == (None, None, None)

    lineup_event, done, failed, shot, blank_shot = reader.events(10)
    assert (lineup_event.player, lineup_event.location) == (None, None)
    assert (lineup_event.pass_detail, lineup_event.shot_xg) == (None, None)
    assert done.player is not None and done.player.name == "Test Player One"
    assert done.location == (60.0, 40.0)
    assert done.pass_detail is not None and done.pass_detail.recipient is not None
    assert done.pass_detail.recipient.id == 8
    assert done.pass_detail.end_location == (70.0, 45.5)
    assert done.pass_detail.outcome is None and done.pass_detail.is_complete
    assert failed.pass_detail is not None and failed.pass_detail.recipient is None
    assert failed.pass_detail.outcome == "Incomplete"
    assert not failed.pass_detail.is_complete
    assert shot.shot_xg == 0.0 and blank_shot.shot_xg is None

    (lineup,) = reader.lineups(10)
    assert lineup.team.name == "Synthetic Otters"
    first, second = lineup.players
    assert (first.jersey_number, second.jersey_number) == (9, None)
    assert second.nickname is None
    assert [str(r.url).removeprefix(BASE) for r in requests] == [
        "data/matches/1/2.json",
        "data/events/10.json",
        "data/lineups/10.json",
    ]


def test_replay_is_local_and_identical(tmp_path):
    first, _ = make(tmp_path, reply(EVENTS))
    parsed = first.events(10)
    path = tmp_path / COMMIT / "data" / "events" / "10.json"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    recorded = manifest(tmp_path)
    second, requests = make(tmp_path)
    assert second.events(10) == parsed
    assert requests == []
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    assert manifest(tmp_path) == recorded


def test_manifest_keeps_earlier_files_for_offline_replay(tmp_path):
    first, _ = make(tmp_path, reply([MATCH]), reply(EVENTS), reply(LINEUPS))
    parsed = (first.matches(1, 2), first.events(10), first.lineups(10))
    assert sorted(manifest(tmp_path)["files"]) == [
        "data/events/10.json",
        "data/lineups/10.json",
        "data/matches/1/2.json",
    ]
    second, requests = make(tmp_path)
    assert (second.matches(1, 2), second.events(10), second.lineups(10)) == parsed
    assert requests == []


def populated(tmp_path):
    make(tmp_path, reply([COMPETITION]))[0].competitions()
    return tmp_path / COMMIT / "data" / "competitions.json"


def assert_integrity_error(tmp_path):
    reader, requests = make(tmp_path, reply([COMPETITION]))
    with pytest.raises(SnapshotIntegrityError) as caught:
        reader.competitions()
    assert requests == []
    assert "Synthetic League" not in str(caught.value)
    return caught.value


def test_tampered_file_is_never_overwritten(tmp_path):
    path = populated(tmp_path)
    path.write_bytes(b"[]")
    assert assert_integrity_error(tmp_path).path == path
    assert path.read_bytes() == b"[]"


def test_orphan_file_is_rejected(tmp_path):
    path = populated(tmp_path)
    (tmp_path / COMMIT / "manifest.json").unlink()
    assert_integrity_error(tmp_path)
    assert path.read_bytes() == body([COMPETITION])


@pytest.mark.parametrize(
    "content",
    [
        b"not json",
        b"[]",
        b"{}",
        json.dumps({"commit": "f" * 40, "files": {}}).encode(),
        json.dumps({"commit": COMMIT, "files": {"data/competitions.json": 1}}).encode(),
    ],
)
def test_corrupted_manifest_is_rejected_and_kept(tmp_path, content):
    populated(tmp_path)
    path = tmp_path / COMMIT / "manifest.json"
    path.write_bytes(content)
    assert_integrity_error(tmp_path)
    assert path.read_bytes() == content


def test_deleted_file_is_refetched_only_if_it_matches_the_manifest(tmp_path):
    path = populated(tmp_path)
    path.unlink()
    recorded = manifest(tmp_path)
    changed, _ = make(tmp_path, reply([COMPETITION, COMPETITION]))
    with pytest.raises(SnapshotIntegrityError):
        changed.competitions()
    assert not path.exists()
    make(tmp_path, reply([COMPETITION]))[0].competitions()
    assert path.read_bytes() == body([COMPETITION])
    assert manifest(tmp_path) == recorded


@pytest.mark.parametrize(
    "commit",
    ["main", "0" * 39, "0" * 41, COMMIT.upper(), f"{COMMIT}\n", "../" + "0" * 37, ""],
)
def test_invalid_commit(tmp_path, commit):
    with pytest.raises(ProviderConfigError):
        make(tmp_path, commit=commit)


@pytest.mark.parametrize("bad", [0, -1, True, "1", "../x", 1.0, None, 2**31, 10**100])
def test_invalid_ids(tmp_path, bad):
    reader, requests = make(tmp_path)
    for call in (
        lambda: reader.events(bad),
        lambda: reader.lineups(bad),
        lambda: reader.matches(bad, 1),
        lambda: reader.matches(1, bad),
    ):
        with pytest.raises(ProviderConfigError):
            call()
    assert requests == [] and stored_files(tmp_path) == []


@pytest.mark.parametrize("status", [404, 302])
def test_client_errors_and_redirects_are_not_retried(tmp_path, status):
    headers = {"location": "https://evil.example"}
    reader, requests = make(tmp_path, httpx.Response(status, headers=headers))
    with pytest.raises(ProviderHTTPError) as caught:
        reader.events(10)
    assert caught.value.status == status
    assert len(requests) == 1 and stored_files(tmp_path) == []


@pytest.mark.parametrize(
    "failure", [httpx.Response(503), httpx.ReadTimeout, httpx.ConnectError]
)
def test_transient_failure_then_success(tmp_path, failure):
    sleeps: list[float] = []
    reader, requests = make(tmp_path, failure, reply([]), sleeps=sleeps)
    assert reader.competitions() == ()
    assert len(requests) == 2 and sleeps == [1]
    assert requests[0].extensions["timeout"]["read"] == 30


@pytest.mark.parametrize(
    "failure,error_type",
    [
        (httpx.Response(500), ProviderHTTPError),
        (httpx.ReadTimeout, ProviderUnavailable),
    ],
)
def test_retries_are_bounded(tmp_path, failure, error_type):
    sleeps: list[float] = []
    reader, requests = make(tmp_path, failure, failure, failure, sleeps=sleeps)
    with pytest.raises(error_type):
        reader.competitions()
    assert len(requests) == 3 and sleeps == [1, 2]
    assert stored_files(tmp_path) == []


def test_decoding_error_is_a_contract_error_without_retry(tmp_path):
    reader, requests = make(tmp_path, httpx.DecodingError)
    with pytest.raises(ProviderContractError):
        reader.competitions()
    assert len(requests) == 1


@pytest.mark.parametrize(
    "content",
    [b"not json", b"{}", b'"text"', b"\xff\xfe\x00", b"[" * 100_000, b""],
)
def test_invalid_payload_leaves_nothing_on_disk(tmp_path, content):
    reader, _ = make(tmp_path, httpx.Response(200, content=content))
    with pytest.raises(ProviderContractError):
        reader.competitions()
    assert stored_files(tmp_path) == []


@pytest.mark.parametrize("failing", ["competitions.json", "manifest.json"])
def test_failed_write_leaves_nothing_behind(tmp_path, monkeypatch, failing):
    replace = os.replace

    def broken(source, target):
        if os.path.basename(target) == failing:
            raise OSError("synthetic disk failure")
        replace(source, target)

    monkeypatch.setattr(os, "replace", broken)
    reader, _ = make(tmp_path, reply([COMPETITION]))
    with pytest.raises(OSError):
        reader.competitions()
    assert stored_files(tmp_path) == []


@pytest.mark.parametrize(
    "method,payload,field",
    [
        ("competitions", [{**COMPETITION, "season_id": None}], "[0].season_id"),
        ("competitions", [{**COMPETITION, "competition_id": True}],
         "[0].competition_id"),
        ("competitions", ["secret payload"], "[0]"),
        ("matches", [{**MATCH, "home_team": {}}], "[0].home_team.home_team_id"),
        ("matches", [{**MATCH, "home_score": "secret"}], "[0].home_score"),
        ("events", [event(1, "Pass")], "[0].pass"),
        ("events", [event(1, "Pass", **{"pass": {}})], "[0].pass.end_location"),
        ("events", [event(1, "Carry", location=[1])], "[0].location"),
        ("events", [event(1, "Carry", location=[1, float("nan")])], "[0].location"),
        ("events", [event(1, "Shot", shot={"statsbomb_xg": 10**400})],
         "[0].shot.statsbomb_xg"),
        ("lineups", [{**LINEUPS[0], "lineup": [{}]}], "[0].lineup[0].player_id"),
    ],
)  # fmt: skip
def test_invalid_fields_name_the_path_and_field_only(tmp_path, method, payload, field):
    reader, _ = make(tmp_path, reply(payload))
    args = {"competitions": (), "matches": (1, 2), "events": (10,), "lineups": (10,)}
    with pytest.raises(SnapshotFieldError) as caught:
        getattr(reader, method)(*args[method])
    assert caught.value.field == field
    assert caught.value.path.is_relative_to(tmp_path / COMMIT / "data")
    assert field in str(caught.value) and "secret" not in str(caught.value)
