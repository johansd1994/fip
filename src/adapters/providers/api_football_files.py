"""Season fixtures previously saved to disk as fixtures_{league}_{season}.json."""

import json
import math
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from src.application.ports import FetchedPayload, LocalSeasonFile

_NAME = re.compile(r"fixtures_([0-9]{1,9})_([0-9]{4})\.json")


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
    # The file format holds a whole season, so it is a single page.
    return FetchedPayload(response, results, 1, observed_at)


def read_season_files(directory: Path) -> Iterator[LocalSeasonFile]:
    """Season files in name order; other files are ignored."""
    for path in sorted(directory.iterdir()):
        match = _NAME.fullmatch(path.name)
        if match and path.is_file():
            params = {"league": int(match[1]), "season": int(match[2])}
            yield LocalSeasonFile(path.name, params, _read(path))
