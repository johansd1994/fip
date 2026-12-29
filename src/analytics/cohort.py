"""The cohort and temporal split of the sprint 03 design, in one place."""

from dataclasses import dataclass, replace
from enum import StrEnum

METRIC_VERSION = "team_match_metrics-1"


class Role(StrEnum):
    TRAIN = "train"
    VALIDATION = "validation"
    TEST = "test"


class Group(StrEnum):
    MAIN = "main"
    RELEGATION = "relegation"
    CUPS = "cups"
    OTHER = "other"  # reported in coverage, never analysed


class SealedSeason(Exception):
    """Results of this season must not be read yet."""


@dataclass(frozen=True)
class Opening:
    """Permission to read one sealed season, passed explicitly by whoever reads.

    Only the final evaluation creates one (sprint 06).
    """

    season: str


@dataclass(frozen=True)
class Season:
    label: str  # starting year
    role: Role

    @property
    def sealed(self) -> bool:
        return self.role is Role.TEST


@dataclass(frozen=True)
class Competition:
    external_id: str
    name: str
    cup: bool = False


@dataclass(frozen=True)
class Cohort:
    provider: str
    competitions: tuple[Competition, ...]
    seasons: tuple[Season, ...]

    @property
    def open_seasons(self) -> tuple[str, ...]:
        return tuple(s.label for s in self.seasons if not s.sealed)

    @property
    def sealed_seasons(self) -> tuple[str, ...]:
        return tuple(s.label for s in self.seasons if s.sealed)

    def readable(self, opening: Opening | None = None) -> tuple[str, ...]:
        """The open seasons, plus the sealed one an opening names."""
        opened = opening.season if opening else None
        return self.open_seasons + tuple(s for s in self.sealed_seasons if s == opened)

    def require_open(self, label: str, opening: Opening | None = None) -> None:
        """An allow list: a season nobody declared is as closed as a sealed one."""
        if label not in self.readable(opening):
            raise SealedSeason(label)

    def group(self, external_id: str, stage: str) -> Group:
        for competition in self.competitions:
            if competition.external_id != external_id:
                continue
            if competition.cup:
                return Group.CUPS
            if stage == "regular_season":
                return Group.MAIN
            if stage == "relegation":
                return Group.RELEGATION
        return Group.OTHER


COHORT = Cohort(
    provider="api_football",
    competitions=(
        Competition("39", "Premier League"),
        Competition("140", "La Liga"),
        Competition("135", "Serie A"),
        Competition("61", "Ligue 1"),
        Competition("78", "Bundesliga"),
        Competition("2", "Champions League", cup=True),
        Competition("3", "Europa League", cup=True),
    ),
    seasons=(
        Season("2022", Role.TRAIN),
        Season("2023", Role.VALIDATION),
        Season("2024", Role.TEST),
    ),
)


def fitting_cohort(first: int, current: int) -> Cohort:
    """Every season since `first`, sealed ones included, to fit team strengths.

    For the predictions of matches not played yet (docs/ml/02). It reads sealed
    results only to fit: never score or choose anything with it.
    """
    seasons = tuple(Season(str(y), Role.TRAIN) for y in range(first, current + 1))
    return replace(COHORT, seasons=seasons)
