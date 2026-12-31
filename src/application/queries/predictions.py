"""The stored prediction of one match, or why there is none."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.analytics.cohort import COHORT
from src.application.errors import ResourceNotFound
from src.application.queries.cards import Cards, StoredCards, describe_cards
from src.application.queries.upcoming import (
    CountingRows,
    UpcomingPrediction,
    describe,
)

# Cups have no model.
_MODELLED = frozenset(c.external_id for c in COHORT.competitions if not c.cup)
# By kind of evaluation block, the first part of its stored name ("test-2024-08").
# The publisher accepts only these kinds, so what it stores can always be read.
SPLIT_OF_BLOCK = {"comparison": "validation", "test": "test"}


@dataclass(frozen=True)
class StoredPrediction:
    version_id: str
    family: str
    phase: str
    cutoff_at: datetime
    kickoff_at: datetime
    block: str  # of the walk-forward evaluation that produced it
    probabilities: tuple[float, float, float]  # home, draw, away
    expected_goals: tuple[float, float] | None
    rho: float | None  # only with a matrix
    matrix: Sequence[Sequence[float]] | None
    tail: float | None
    feature_version: str
    warnings: tuple[str, ...]
    evaluation_sha256: str
    params_sha256: str
    from_registered_artifact: bool
    published_at: datetime


@dataclass(frozen=True)
class PredictionLookup:
    """What one snapshot of the database says about a fixture and a version."""

    competition: str | None  # the provider's league id
    champion: str | None  # version id
    known_version: bool  # the asked one, or the champion
    prediction: StoredPrediction | None
    kickoff_at: datetime | None = None  # of the current revision
    # First and last kickoff the version has predictions for, when it has none
    # for this fixture.
    published: tuple[datetime, datetime] | None = None
    # Predicted before kickoff, for a match without an evaluated prediction.
    upcoming: CountingRows | None = None
    cards: StoredCards | None = None


class PredictionQueries(Protocol):
    def fixture_prediction(
        self, fixture_id: int, version_id: str | None
    ) -> PredictionLookup | None:
        """None: unknown fixture. version_id None asks for the champion."""
        ...


@dataclass(frozen=True)
class Outcomes:
    home: float
    draw: float
    away: float


@dataclass(frozen=True)
class Goals:
    home: float
    away: float


@dataclass(frozen=True)
class JointDistribution:
    """matrix[h][a]: h home and a away goals. tail: mass beyond the grid."""

    model_version: str
    family: str
    rho: float
    matrix: Sequence[Sequence[float]]
    tail: float


@dataclass(frozen=True)
class Provenance:
    block: str
    evaluation_sha256: str
    params_sha256: str
    from_registered_artifact: bool


@dataclass(frozen=True)
class Prediction:
    model_version: str
    family: str
    is_champion: bool
    phase: str
    cutoff_at: datetime
    kickoff_at: datetime
    evaluation_split: str
    probabilities: Outcomes
    expected_goals: Goals | None
    expected_goals_unavailable_reason: str | None
    joint_distribution: JointDistribution | None
    joint_distribution_unavailable_reason: str | None
    feature_version: str
    warnings: tuple[str, ...]
    provenance: Provenance
    published_at: datetime


@dataclass(frozen=True)
class FixturePredictions:
    fixture_id: int
    prediction: Prediction | None
    unavailable_reason: str | None
    upcoming: UpcomingPrediction | None = None
    cards: Cards | None = None


def _prediction(found: StoredPrediction, champion: str | None) -> Prediction:
    goals = distribution = goals_reason = distribution_reason = None
    if found.expected_goals is None:
        goals_reason = distribution_reason = "model_does_not_estimate_goals"
    else:
        goals = Goals(*found.expected_goals)
        if found.matrix is None:
            distribution_reason = "model_without_score_matrix"
    if found.matrix is not None:
        # Stored together: the table refuses a matrix without them.
        assert found.rho is not None and found.tail is not None
        distribution = JointDistribution(
            found.version_id, found.family, found.rho, found.matrix, found.tail
        )
    return Prediction(
        model_version=found.version_id,
        family=found.family,
        is_champion=found.version_id == champion,
        phase=found.phase,
        cutoff_at=found.cutoff_at,
        kickoff_at=found.kickoff_at,
        evaluation_split=SPLIT_OF_BLOCK[found.block.split("-", 1)[0]],
        probabilities=Outcomes(*found.probabilities),
        expected_goals=goals,
        expected_goals_unavailable_reason=goals_reason,
        joint_distribution=distribution,
        joint_distribution_unavailable_reason=distribution_reason,
        feature_version=found.feature_version,
        warnings=found.warnings,
        provenance=Provenance(
            found.block,
            found.evaluation_sha256,
            found.params_sha256,
            found.from_registered_artifact,
        ),
        published_at=found.published_at,
    )


def _outside(found: PredictionLookup) -> bool:
    if found.published is None or found.kickoff_at is None:
        return False
    first, last = found.published
    return not first <= found.kickoff_at <= last


class GetPrediction:
    def __init__(self, queries: PredictionQueries) -> None:
        self._queries = queries

    def execute(self, fixture_id: int, version_id: str | None) -> FixturePredictions:
        found = self._queries.fixture_prediction(fixture_id, version_id)
        if found is None or (version_id is not None and not found.known_version):
            raise ResourceNotFound
        if found.prediction is not None and found.competition in _MODELLED:
            served = _prediction(found.prediction, found.champion)
            return FixturePredictions(fixture_id, served, None)
        if found.competition not in _MODELLED:
            reason = "competition_not_modelled"
        elif version_id is None and found.champion is None:
            reason = "no_champion"
        elif _outside(found):
            reason = "outside_published_period"
        else:
            reason = "not_published"
        upcoming = cards = None
        if version_id is None and found.competition in _MODELLED:
            upcoming = describe(found.upcoming) if found.upcoming else None
            cards = describe_cards(found.cards) if found.cards else None
        return FixturePredictions(fixture_id, None, reason, upcoming, cards)
