"""openfootball league files, read only to check the results of another source."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from src.adapters.providers.dataset_files import DatasetError
from src.adapters.providers.eleven_footy import to_fixture
from src.domain.calendar_links import Played, contradictions, link_teams
from src.domain.fixtures import InvalidFixture, Score, Stage, normalise_name


@dataclass(frozen=True)
class ControlMatch:
    competition: str  # 11footy code
    day: date
    home: str
    away: str
    score: Score  # 90 minutes; empty when the file has none
    canceled: bool


def read_control(path: Path, competition: str) -> list[ControlMatch]:
    try:
        found = []
        for row in json.loads(path.read_text("utf-8"))["matches"]:
            score = row.get("score")
            # Either {"ft": [h, a], "ht": [...]} or the bare full-time pair.
            pair = score.get("ft") if isinstance(score, dict) else score
            found.append(
                ControlMatch(
                    competition,
                    date.fromisoformat(row["date"]),
                    str(row["team1"]),
                    str(row["team2"]),
                    Score(*pair) if pair else Score(),
                    row.get("status") == "canceled",
                )
            )
        return found
    except (OSError, ValueError, KeyError, TypeError, AttributeError, InvalidFixture):
        raise DatasetError(f"{path.name} no se puede leer") from None


def denied_results(
    matches: Mapping[tuple[str, int], list[dict[str, Any]]],
    control: Sequence[ControlMatch],
    season: str,
) -> tuple[set[str], int]:
    """11footy match ids the control contradicts, and how many it cannot check.

    Its team names differ, so its teams are paired by the calendar first. Only
    the regular season is compared, where a home and away pair names one match:
    play-offs count as unchecked, like a match whose control row says nothing.
    """
    covered = {c.competition for c in control}
    ours, played, names = [], [], {}
    playoffs = 0
    for (code, year), rows in matches.items():
        if code not in covered or str(year) != season:
            continue
        for row in rows:
            try:
                f = to_fixture(row)
            except InvalidFixture:  # the parser will quarantine it
                continue
            if f.stage is not Stage.REGULAR_SEASON:
                playoffs += 1
                continue
            day, score = f.kickoff_at.date(), f.regulation
            home, away = int(f.home.external_id), int(f.away.external_id)
            ours.append((f.external_id, home, away, day, score, False))
            played.append(Played(home, away, (code, day, score)))
            names[home] = {normalise_name(f.home.name)}
            names[away] = {normalise_name(f.away.name)}
    theirs = [
        Played(c.home, c.away, (c.competition, c.day, c.score))
        for c in control
        if c.score.home is not None
    ]
    spelled = {name: normalise_name(name) for c in control for name in (c.home, c.away)}
    teams = {
        name: found.team
        for name, found in link_teams(theirs, played, spelled, names).items()
    }
    linked = [
        ("", teams[c.home], teams[c.away], c.day, c.score, c.canceled)
        for c in control
        if c.home in teams and c.away in teams
    ]
    pairs = {
        (home, away)
        for _, home, away, _, score, canceled in linked
        if canceled or score.home is not None
    }
    unchecked = playoffs + sum((home, away) not in pairs for _, home, away, *_ in ours)
    return contradictions(ours, linked), unchecked
