"""StatsBomb Open Data reader over an immutable local snapshot of one commit.

Files are fetched once, stored byte for byte and recorded in a manifest. Only
single process use is supported: the manifest is not locked. A process killed
between writing a file and its manifest entry leaves an orphan, which is reported
as an integrity error until it is removed by hand.
"""

import hashlib
import json
import math
import os
import re
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

import httpx

from src.application.errors import (
    ProviderConfigError,
    ProviderContractError,
    ProviderError,
    ProviderHTTPError,
    ProviderUnavailable,
    SnapshotFieldError,
    SnapshotIntegrityError,
)

BASE_URL = "https://raw.githubusercontent.com/hudl/open-data"
_TIMEOUT = 30.0
_MAX_RETRIES = 2
_MAX_ID = 2**31 - 1

T = TypeVar("T")
Point = tuple[float, ...]


@dataclass(frozen=True)
class Competition:
    competition_id: int
    season_id: int
    competition_name: str
    season_name: str
    country_name: str | None
    gender: str | None


@dataclass(frozen=True)
class Team:
    team_id: int
    name: str


@dataclass(frozen=True)
class Match:
    match_id: int
    competition_id: int
    season_id: int
    match_date: str
    kick_off: str | None
    home_team: Team
    away_team: Team
    home_score: int | None
    away_score: int | None


@dataclass(frozen=True)
class Ref:
    id: int
    name: str


@dataclass(frozen=True)
class PassDetail:
    recipient: Ref | None
    end_location: Point
    outcome: str | None

    @property
    def is_complete(self) -> bool:
        # StatsBomb only records an outcome when the pass was not completed.
        return self.outcome is None


@dataclass(frozen=True)
class Event:
    id: str
    index: int
    period: int
    timestamp: str
    minute: int
    second: int
    type: str
    team: Ref
    player: Ref | None
    location: Point | None
    pass_detail: PassDetail | None
    shot_xg: float | None


@dataclass(frozen=True)
class LineupPlayer:
    player_id: int
    name: str
    nickname: str | None
    jersey_number: int | None


@dataclass(frozen=True)
class Lineup:
    team: Team
    players: tuple[LineupPlayer, ...]


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError
    return value


def _integer(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError
    return value


def _number(value: object) -> float:
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise ValueError
    number = float(value)  # OverflowError on huge integers
    if not math.isfinite(number):
        raise ValueError
    return number


def _point(value: object) -> Point:
    if not isinstance(value, list) or len(value) not in (2, 3):
        raise ValueError
    return tuple(_number(item) for item in value)


@dataclass(frozen=True)
class _Node:
    """A JSON object that knows where it is, for errors without payload values."""

    value: dict[str, Any]
    path: Path
    field: str

    @classmethod
    def of(cls, value: object, path: Path, field: str) -> "_Node":
        if not isinstance(value, dict):
            raise SnapshotFieldError(path, field)
        return cls(value, path, field)

    def _name(self, key: str) -> str:
        return f"{self.field}.{key}"

    def optional(self, key: str, convert: Callable[[object], T]) -> T | None:
        value = self.value.get(key)
        if value is None:
            return None
        try:
            return convert(value)
        except (ValueError, OverflowError):
            raise SnapshotFieldError(self.path, self._name(key)) from None

    def required(self, key: str, convert: Callable[[object], T]) -> T:
        result = self.optional(key, convert)
        if result is None:
            raise SnapshotFieldError(self.path, self._name(key))
        return result

    def child(self, key: str) -> "_Node":
        return _Node.of(self.value.get(key), self.path, self._name(key))

    def optional_child(self, key: str) -> "_Node | None":
        return None if self.value.get(key) is None else self.child(key)

    def children(self, key: str) -> list["_Node"]:
        items = self.value.get(key)
        if not isinstance(items, list):
            raise SnapshotFieldError(self.path, self._name(key))
        return [
            _Node.of(item, self.path, f"{self._name(key)}[{i}]")
            for i, item in enumerate(items)
        ]


def _competition(node: _Node) -> Competition:
    return Competition(
        competition_id=node.required("competition_id", _integer),
        season_id=node.required("season_id", _integer),
        competition_name=node.required("competition_name", _text),
        season_name=node.required("season_name", _text),
        country_name=node.optional("country_name", _text),
        gender=node.optional("competition_gender", _text),
    )


def _team(node: _Node, prefix: str) -> Team:
    return Team(
        node.required(f"{prefix}_id", _integer),
        node.required(f"{prefix}_name", _text),
    )


def _match(node: _Node) -> Match:
    return Match(
        match_id=node.required("match_id", _integer),
        competition_id=node.child("competition").required("competition_id", _integer),
        season_id=node.child("season").required("season_id", _integer),
        match_date=node.required("match_date", _text),
        kick_off=node.optional("kick_off", _text),
        home_team=_team(node.child("home_team"), "home_team"),
        away_team=_team(node.child("away_team"), "away_team"),
        home_score=node.optional("home_score", _integer),
        away_score=node.optional("away_score", _integer),
    )


def _ref(node: _Node) -> Ref:
    return Ref(node.required("id", _integer), node.required("name", _text))


def _optional_ref(node: _Node, key: str) -> Ref | None:
    child = node.optional_child(key)
    return None if child is None else _ref(child)


def _pass(node: _Node) -> PassDetail:
    outcome = node.optional_child("outcome")
    return PassDetail(
        recipient=_optional_ref(node, "recipient"),
        end_location=node.required("end_location", _point),
        outcome=None if outcome is None else outcome.required("name", _text),
    )


def _event(node: _Node) -> Event:
    type_name = node.child("type").required("name", _text)
    shot = node.optional_child("shot")
    return Event(
        id=node.required("id", _text),
        index=node.required("index", _integer),
        period=node.required("period", _integer),
        timestamp=node.required("timestamp", _text),
        minute=node.required("minute", _integer),
        second=node.required("second", _integer),
        type=type_name,
        team=_ref(node.child("team")),
        player=_optional_ref(node, "player"),
        location=node.optional("location", _point),
        pass_detail=_pass(node.child("pass")) if type_name == "Pass" else None,
        shot_xg=None if shot is None else shot.optional("statsbomb_xg", _number),
    )


def _lineup_player(node: _Node) -> LineupPlayer:
    return LineupPlayer(
        player_id=node.required("player_id", _integer),
        name=node.required("player_name", _text),
        nickname=node.optional("player_nickname", _text),
        jersey_number=node.optional("jersey_number", _integer),
    )


def _lineup(node: _Node) -> Lineup:
    return Lineup(
        team=_team(node, "team"),
        players=tuple(_lineup_player(item) for item in node.children("lineup")),
    )


def _id(value: object) -> int:
    # Only bounded positive integers reach a path, so traversal is impossible.
    if not isinstance(value, int) or isinstance(value, bool):
        raise ProviderConfigError("StatsBomb ids must be positive integers")
    if not 0 < value <= _MAX_ID:
        raise ProviderConfigError("StatsBomb ids must be positive integers")
    return value


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _write_atomic(target: Path, content: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)


class StatsBombReader:
    """Read one pinned commit of StatsBomb Open Data. Single process use only."""

    def __init__(
        self,
        *,
        commit: str,
        root: Path,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], datetime] = _utc_now,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ProviderConfigError("commit must be 40 lowercase hex characters")
        self._commit = commit
        self._directory = Path(root) / commit
        self._manifest = self._directory / "manifest.json"
        self._clock = clock
        self._sleep = sleep
        self._http = httpx.Client(
            timeout=_TIMEOUT, transport=transport, follow_redirects=False
        )

    def close(self) -> None:
        self._http.close()

    def competitions(self) -> tuple[Competition, ...]:
        return self._read("data/competitions.json", _competition)

    def matches(self, competition_id: int, season_id: int) -> tuple[Match, ...]:
        path = f"data/matches/{_id(competition_id)}/{_id(season_id)}.json"
        return self._read(path, _match)

    def events(self, match_id: int) -> tuple[Event, ...]:
        return self._read(f"data/events/{_id(match_id)}.json", _event)

    def lineups(self, match_id: int) -> tuple[Lineup, ...]:
        return self._read(f"data/lineups/{_id(match_id)}.json", _lineup)

    def _read(self, name: str, parse: Callable[[_Node], T]) -> tuple[T, ...]:
        path = self._directory / name
        return tuple(
            parse(_Node.of(item, path, f"[{i}]"))
            for i, item in enumerate(self._load(name))
        )

    def _load(self, name: str) -> list[Any]:
        path = self._directory / name
        entries = self._entries()
        entry = entries.get(name)
        if path.exists():
            if entry is None:
                raise SnapshotIntegrityError(path, "File has no manifest entry")
            content = path.read_bytes()
            self._verify(path, content, entry)
            return self._decode(path, content)

        url = f"{BASE_URL}/{self._commit}/{name}"
        content = self._fetch(url)
        items = self._decode(path, content)
        if entry is None:
            entries[name] = {
                "sha256": hashlib.sha256(content).hexdigest(),
                "size": len(content),
                "fetched_at": self._clock().astimezone(UTC).isoformat(),
                "url": url,
            }
        else:
            self._verify(path, content, entry)
        self._store(path, content, entries)
        return items

    def _entries(self) -> dict[str, Any]:
        if not self._manifest.exists():
            return {}
        try:
            manifest = json.loads(self._manifest.read_bytes())
        except (ValueError, RecursionError):
            manifest = None
        files = manifest.get("files") if isinstance(manifest, dict) else None
        if not (
            isinstance(files, dict)
            and manifest.get("commit") == self._commit
            and all(
                isinstance(entry, dict)
                and isinstance(entry.get("sha256"), str)
                and isinstance(entry.get("size"), int)
                for entry in files.values()
            )
        ):
            raise SnapshotIntegrityError(self._manifest, "Corrupted manifest")
        return files

    def _verify(self, path: Path, content: bytes, entry: dict[str, Any]) -> None:
        if (
            len(content) != entry["size"]
            or hashlib.sha256(content).hexdigest() != entry["sha256"]
        ):
            raise SnapshotIntegrityError(path, "Content does not match the manifest")

    def _decode(self, path: Path, content: bytes) -> list[Any]:
        try:
            items = json.loads(content)
        except (ValueError, RecursionError):
            items = None
        if not isinstance(items, list):
            raise ProviderContractError(f"Expected a JSON list for {path}")
        return items

    def _store(self, path: Path, content: bytes, entries: dict[str, Any]) -> None:
        manifest = {"commit": self._commit, "files": entries}
        encoded = json.dumps(manifest, indent=2, sort_keys=True).encode()
        _write_atomic(path, content)
        try:
            _write_atomic(self._manifest, encoded)
        except BaseException:
            path.unlink(missing_ok=True)  # it did not exist before this call
            raise

    def _fetch(self, url: str) -> bytes:
        retry = 0
        while True:
            error: ProviderError
            retryable = True
            try:
                response = self._http.get(url)
            except (httpx.TimeoutException, httpx.TransportError):
                error = ProviderUnavailable(f"Request failed: {url}")
            except httpx.HTTPError:
                raise ProviderContractError(f"Unreadable response: {url}") from None
            else:
                if response.status_code == 200:
                    return response.content
                error = ProviderHTTPError(response.status_code)
                retryable = response.status_code >= 500
            if not retryable or retry == _MAX_RETRIES:
                raise error
            self._sleep(2**retry)
            retry += 1
