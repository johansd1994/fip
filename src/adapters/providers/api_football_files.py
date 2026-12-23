"""Provider answers previously saved to disk, one file per season or fixture."""

import json
import math
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from src.adapters.providers.api_football import (
    EVENTS_ENDPOINT,
    FIXTURES_ENDPOINT,
    INJURIES_ENDPOINT,
    LINEUPS_ENDPOINT,
    PLAYERS_ENDPOINT,
    STATISTICS_ENDPOINT,
)
from src.application.ports import FetchedPayload, FileShape, LocalSeasonFile


def _reject_constant(value: str) -> None:
    raise ValueError("Non-finite numbers are not valid JSON")


def _finite_float(value: str) -> float:
    number = float(value)  # an overflowing literal such as 1e400 becomes infinity
    if not math.isfinite(number):
        raise ValueError("Number is out of range")
    return number


def _read(path: Path) -> FetchedPayload | None:
    try:
        body = json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
        observed_at = datetime.fromisoformat(body["observed_at"])
        results, response = body["results"], body["response"]
        if (
            observed_at.utcoffset() is None
            or type(results) is not int
            or not isinstance(response, list)
        ):
            return None
        # Converting overflows for dates at the edge of the supported range.
        observed_at = observed_at.astimezone(UTC)
    except (
        OSError,
        OverflowError,
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
    ):
        return None
    # A file holds a whole answer, so it is a single page.
    return FetchedPayload(response, results, 1, observed_at)


def _season(match: re.Match[str]) -> dict[str, int]:
    return {"league": int(match[1]), "season": int(match[2])}


def _fixture(match: re.Match[str]) -> dict[str, int]:
    return {"fixture": int(match[1])}


_SEASON = r"_([0-9]{1,9})_([0-9]{4})\.json"
_DETAIL = r"_([0-9]{1,12})\.json"
_KINDS = (
    (
        re.compile("fixtures" + _SEASON),
        _season,
        FileShape.SEASON_FIXTURES,
        FIXTURES_ENDPOINT,
    ),
    (
        re.compile("injuries" + _SEASON),
        _season,
        FileShape.SEASON_INJURIES,
        INJURIES_ENDPOINT,
    ),
    (
        re.compile("events" + _DETAIL),
        _fixture,
        FileShape.FIXTURE_EVENTS,
        EVENTS_ENDPOINT,
    ),
    *(
        (re.compile(name + _DETAIL), _fixture, FileShape.FIXTURE_DETAIL, endpoint)
        for name, endpoint in (
            ("statistics", STATISTICS_ENDPOINT),
            ("lineups", LINEUPS_ENDPOINT),
            ("players", PLAYERS_ENDPOINT),
        )
    ),
)


def read_season_files(directory: Path) -> Iterator[LocalSeasonFile]:
    """Season and fixture files in name order; other files are ignored."""
    for path in sorted(directory.iterdir()):
        for pattern, params, shape, endpoint in _KINDS:
            match = pattern.fullmatch(path.name)
            if match and path.is_file():
                yield LocalSeasonFile(
                    path.name, params(match), _read(path), shape, endpoint
                )
