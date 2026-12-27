"""How published probabilities compare with what happened. Nothing is fitted."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.application.errors import ResourceNotFound
from src.application.queries.common import Clock, Freshness, Scope, freshness_of
from src.application.queries.predictions import SPLIT_OF_BLOCK
from src.domain.fixtures import FINISHED_STATUSES

# The same bins as the evaluation report: pure Python, no ML library behind it.
from src.ml.evaluation.metrics import reliability

_BINS = 10
_OUTCOMES = ("home", "draw", "away")
_AWARDED = frozenset({"AWD", "WO"})
_BLOCKS = {split: f"{kind}-" for kind, split in SPLIT_OF_BLOCK.items()}


@dataclass(frozen=True)
class PublishedOutcome:
    probabilities: tuple[float, float, float]  # home, draw, away
    status: str | None  # of the current revision
    score: tuple[int, int] | None  # at 90 minutes


@dataclass(frozen=True)
class CalibrationSource:
    family: str
    published: int  # every stored row of the split
    matches: Sequence[PublishedOutcome]  # one per fixture: its latest cutoff
    scope: Scope


class CalibrationQueries(Protocol):
    def calibration(
        self, version_id: str, block_prefix: str
    ) -> CalibrationSource | None:
        """None: unknown version."""
        ...


@dataclass(frozen=True)
class CalibrationBin:
    lower: float
    upper: float
    n: int
    mean_predicted: float | None  # None exactly when n is 0
    observed_frequency: float | None


@dataclass(frozen=True)
class OutcomeCalibration:
    outcome: str
    bins: tuple[CalibrationBin, ...]


@dataclass(frozen=True)
class CalibrationCounts:
    """published is the sum of all the others."""

    published: int
    scored: int
    awarded: int
    not_finished: int
    without_result: int
    superseded: int


@dataclass(frozen=True)
class Calibration:
    model_version: str
    family: str
    split: str
    availability: str
    calibrated: bool
    predictions: CalibrationCounts
    outcomes: tuple[OutcomeCalibration, ...] | None
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


def _result(score: tuple[int, int]) -> int:
    home, away = score
    return 0 if home > away else 1 if home == away else 2


def _outcomes(
    scored: Sequence[tuple[tuple[float, float, float], int]],
) -> tuple[OutcomeCalibration, ...]:
    found = []
    # reliability() leaves out the empty bins and its low is position / _BINS:
    # here every bin is listed, so each filled one goes back to its position.
    for index, name in enumerate(_OUTCOMES):
        filled = {
            round(one.low * _BINS): one
            for one in reliability(
                [p[index] for p, _ in scored],
                [result == index for _, result in scored],
                _BINS,
            )
        }
        bins = []
        for position in range(_BINS):
            one = filled.get(position)
            bins.append(
                CalibrationBin(
                    position / _BINS,
                    (position + 1) / _BINS,
                    one.n if one else 0,
                    one.predicted if one else None,
                    one.observed if one else None,
                )
            )
        found.append(OutcomeCalibration(name, tuple(bins)))
    return tuple(found)


class GetCalibration:
    def __init__(self, queries: CalibrationQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self, version_id: str, split: str) -> Calibration:
        found = self._queries.calibration(version_id, _BLOCKS[split])
        if found is None:
            raise ResourceNotFound
        scored = []
        awarded = not_finished = without_result = 0
        for match in found.matches:
            if match.status in _AWARDED:
                awarded += 1
            elif match.status not in FINISHED_STATUSES:
                not_finished += 1
            elif match.score is None:
                without_result += 1
            else:
                scored.append((match.probabilities, _result(match.score)))
        if not found.published:
            availability = "not_published"
        else:
            availability = "available" if scored else "no_results"
        counts = CalibrationCounts(
            published=found.published,
            scored=len(scored),
            awarded=awarded,
            not_finished=not_finished,
            without_result=without_result,
            superseded=found.published - len(found.matches),
        )
        return Calibration(
            version_id,
            found.family,
            split,
            availability,
            False,
            counts,
            _outcomes(scored) if scored else None,
            found.scope.observed_at,
            found.scope.sources,
            freshness_of(found.scope, self._clock()),
        )
