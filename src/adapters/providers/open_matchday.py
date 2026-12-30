"""Open Matchday result files: reader and parser of the stored rows.

Only the columns in use are read. The file text is data from a third party:
messages name the file, the line and the field, never a value.
"""

import csv
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from src.adapters.providers.dataset_files import DatasetError
from src.application.ports import RejectedRow, RowWarning
from src.domain.fixtures import Score

ENDPOINT = "results"
_STORED = ("date", "time", "home", "away", "ft_home", "ft_away", "source")
_COLUMNS = (*_STORED, "ft_result")  # the last one is only checked
_LONGEST_NAME = 60
# The source writes every time one hour ahead of UTC, all year.
_AHEAD = timedelta(hours=1)


@dataclass(frozen=True)
class ResultRow:
    index: int
    home: str
    away: str
    day: date
    kickoff_at: datetime | None  # UTC
    score: Score


@dataclass(frozen=True)
class ResultBatch:
    """RowBatch of result rows."""

    rows: tuple[ResultRow, ...]
    rejected: tuple[RejectedRow, ...]
    warnings: tuple[RowWarning, ...]
    row_count: int


def _checked(row: Mapping[str, Any], index: int) -> ResultRow:
    """ValueError names the field."""
    home, away = row["home"], row["away"]
    for field, name in (("home", home), ("away", away)):
        if not (isinstance(name, str) and 0 < len(name) <= _LONGEST_NAME):
            raise ValueError(field)
    if home == away:
        raise ValueError("away")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(row["date"])):
        raise ValueError("date")
    try:
        day = date.fromisoformat(row["date"])
    except ValueError:
        raise ValueError("date") from None
    kickoff = None
    if row["time"]:
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(row["time"])):
            raise ValueError("time")
        local = datetime.fromisoformat(f"{row['date']}T{row['time']}")
        kickoff = local.replace(tzinfo=UTC) - _AHEAD
    goals = [row["ft_home"], row["ft_away"]]
    if not all(type(g) is int and 0 <= g < 100 for g in goals):
        raise ValueError("ft_home, ft_away")
    if not (isinstance(row["source"], str) and len(row["source"]) <= 30):
        raise ValueError("source")
    return ResultRow(index, home, away, day, kickoff, Score(*goals))


def _goals(text: str) -> int | str:
    return int(text) if re.fullmatch(r"\d{1,2}", text) else text


def read_results(path: Path) -> list[dict[str, Any]]:
    """The stored fields of every row, or DatasetError: a file is all or nothing."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            missing = [c for c in _COLUMNS if c not in (reader.fieldnames or ())]
            if missing:
                raise DatasetError(
                    f"{path.name}: faltan columnas: {', '.join(missing)}"
                )
            found: list[dict[str, Any]] = []
            seen: set[tuple[str, str, str]] = set()
            for line, raw in enumerate(reader, start=2):
                row: dict[str, Any] = {c: (raw[c] or "").strip() for c in _COLUMNS}
                row["ft_home"] = _goals(row["ft_home"])
                row["ft_away"] = _goals(row["ft_away"])
                winner = row.pop("ft_result")
                try:
                    score = _checked(row, line).score
                    assert score.home is not None and score.away is not None
                    difference = score.home - score.away
                    if winner != (
                        "D" if not difference else "H" if difference > 0 else "A"
                    ):
                        raise ValueError("ft_result")
                    key = row["home"], row["away"], row["date"]
                    if key in seen:
                        raise ValueError("partido repetido")
                except ValueError as error:
                    raise DatasetError(f"{path.name}, línea {line}: {error}") from None
                seen.add(key)
                found.append(row)
            return found
    except (OSError, UnicodeDecodeError, csv.Error):
        raise DatasetError(f"{path.name} no se puede leer") from None


# Source column of the player files to the code API-Football's statistics use.
# shots_faced is zero in every row, so it is not collected; xG is not ours.
PLAYER_STATS = {
    "minutes": "games.minutes",
    "goals": "goals.total",
    "assists": "goals.assists",
    "own_goals": "goals.own",
    "shots": "shots.total",
    "sot": "shots.on",
    "fouls_committed": "fouls.committed",
    "fouls_suffered": "fouls.drawn",
    "yellow": "cards.yellow",
    "red": "cards.red",
    "saves": "goals.saves",
    "goals_conceded": "goals.conceded",
}
# `team` is not read: it spells the club differently from `home` and `away`.
_WHO = ("date", "home", "away", "side", "player_id", "name", "position", "starter")


def _appearance(raw: Mapping[str, str]) -> dict[str, Any]:
    """ValueError names the field. A blank number is unknown."""
    row: dict[str, Any] = {c: (raw[c] or "").strip() for c in (*_WHO, *PLAYER_STATS)}
    for field in ("home", "away", "name"):
        if not 0 < len(row[field]) <= _LONGEST_NAME:
            raise ValueError(field)
    if row["home"] == row["away"] or row["side"] not in ("H", "A"):
        raise ValueError("away, side")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["date"]):
        raise ValueError("date")
    date.fromisoformat(row["date"])
    if not re.fullmatch(r"\d{1,12}", row["player_id"]):
        raise ValueError("player_id")
    if len(row["position"]) > 10 or row["starter"] not in ("0", "1"):
        raise ValueError("position, starter")
    for field in PLAYER_STATS:
        if not re.fullmatch(r"\d{0,3}", row[field]):
            raise ValueError(field)
        row[field] = int(row[field]) if row[field] else None
    return row


def read_appearances(path: Path) -> list[dict[str, Any]]:
    """Who played. The files never list unused substitutes."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            found = reader.fieldnames or ()
            missing = [c for c in (*_WHO, *PLAYER_STATS) if c not in found]
            if missing:
                raise DatasetError(
                    f"{path.name}: faltan columnas: {', '.join(missing)}"
                )
            rows = []
            for line, raw in enumerate(reader, start=2):
                try:
                    rows.append(_appearance(raw))
                except ValueError as error:
                    raise DatasetError(f"{path.name}, línea {line}: {error}") from None
            return rows
    except (OSError, UnicodeDecodeError, csv.Error):
        raise DatasetError(f"{path.name} no se puede leer") from None


class OpenMatchdayParser:
    """RowParserPort. Change the version whenever the output can change."""

    endpoint = ENDPOINT
    version = "open_matchday-results-1"
    rules: tuple[tuple[str, str], ...] = (
        ("DQ03", "critical"),
        ("DQ_TEAM_MATCH", "critical"),
        ("DQ_FIXTURE_MATCH", "critical"),
        ("DQ_SCORE_CONFLICT", "critical"),  # two rows of one match disagree
        ("DQ_NOT_STARTED", "critical"),  # a score before the kickoff
        ("DQ_MOVED_NO_TIME", "critical"),  # another date and no hour
    )

    def parse(
        self, response: object, params: Mapping[str, Any], results: int
    ) -> ResultBatch:
        invalid = RejectedRow(None, "DQ03", "invalid payload")
        if not (isinstance(response, list) and len(response) == results):
            return ResultBatch((), (invalid,), (), 1)
        try:
            rows = tuple(_checked(row, index) for index, row in enumerate(response))
        except (ValueError, KeyError, TypeError):
            return ResultBatch((), (invalid,), (), len(response))
        return ResultBatch(rows, (), (), len(response))
