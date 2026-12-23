"""A normalised fixture and its rules, independent of any data source.

None means unknown and is never turned into zero.
"""

import unicodedata
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

# Full time, after extra time and decided on penalties.
FINISHED_STATUSES = frozenset({"FT", "AET", "PEN"})


class Stage(StrEnum):
    REGULAR_SEASON = "regular_season"
    RELEGATION = "relegation"
    QUALIFYING = "qualifying"
    GROUP = "group"
    LEAGUE_PHASE = "league_phase"
    KNOCKOUT = "knockout"
    UNKNOWN = "unknown"


class InvalidFixture(Exception):
    """A row or payload breaks a rule. The reason names fields, never values."""

    def __init__(self, rule_id: str, reason: str) -> None:
        super().__init__(f"{rule_id}: {reason}")
        self.rule_id = rule_id
        self.reason = reason


@dataclass(frozen=True)
class Score:
    home: int | None = None
    away: int | None = None

    def __post_init__(self) -> None:
        if (self.home is None) != (self.away is None):
            raise InvalidFixture("DQ02", "score has only one side")
        if any(goals is not None and goals < 0 for goals in (self.home, self.away)):
            raise InvalidFixture("DQ02", "score is negative")


@dataclass(frozen=True)
class League:
    external_id: str
    name: str
    country: str | None


@dataclass(frozen=True)
class Team:
    external_id: str
    name: str


@dataclass(frozen=True)
class Venue:
    external_id: str
    name: str
    city: str | None


@dataclass(frozen=True)
class NormalisedFixture:
    external_id: str
    league: League
    season_label: str
    home: Team
    away: Team
    kickoff_at: datetime  # UTC
    status: str
    round: str
    stage: Stage
    venue: Venue | None
    regulation: Score  # the 90-minute result
    extra_time: Score  # goals in extra time only, not cumulative
    penalties: Score

    def __post_init__(self) -> None:
        if self.home.external_id == self.away.external_id:
            raise InvalidFixture("DQ01", "home and away are the same team")
        if self.status in FINISHED_STATUSES and self.regulation.home is None:
            raise InvalidFixture("DQ02", "finished fixture has no 90-minute score")


def normalise_name(name: str) -> str:
    """Comparison key: no case, accents or repeated spaces."""
    decomposed = unicodedata.normalize("NFKD", name.casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.split())
