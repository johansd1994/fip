"""Stored predictions of matches not played yet, and how they did afterwards.

Reads what `models cli upcoming --write` stored: no request computes a model.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.analytics.cohort import COHORT
from src.application.errors import InvalidCursor
from src.application.queries.cards import (
    CardPerformanceSource,
    Cards,
    StoredCards,
    describe_cards,
)
from src.application.queries.common import (
    Clock,
    Freshness,
    Key,
    Page,
    Scope,
    decode_cursor,
    freshness_of,
    page,
)
from src.application.queries.fixtures import Ref
from src.domain.upcoming import (
    ENOUGH_MATCHES,
    HORIZON,
    clear_favourite,
    favourite,
    likeliest_scores,
    models_agree,
    over_goals,
)
from src.ml.evaluation.metrics import brier, log_loss

_KIND = "upcoming_predictions"
# Cups have no model.
_MODELLED = frozenset(c.external_id for c in COHORT.competitions if not c.cup)
Probabilities = tuple[float, ...]  # home, draw, away


@dataclass(frozen=True)
class StoredUpcoming:
    version_id: str
    family: str
    computed_at: datetime
    published_at: datetime
    probabilities: Probabilities
    expected_goals: tuple[float, float] | None
    matrix: Sequence[Sequence[float]] | None
    trained_through: datetime | None
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class CountingRows:
    """Per version, the last prediction published before the current kickoff."""

    champion: StoredUpcoming | None
    goals: StoredUpcoming | None
    rescheduled: bool = False  # the champion only predicted another kickoff


@dataclass(frozen=True)
class UpcomingRow:
    id: int
    kickoff_at: datetime
    competition: str  # the provider's league id
    league: Ref
    season: str
    home: Ref
    away: Ref
    stored: CountingRows | None
    cards: StoredCards | None = None


@dataclass(frozen=True)
class ModelRef:
    model_version: str
    family: str


@dataclass(frozen=True)
class Measured:
    """One finished match and what had been predicted for it."""

    champion: Probabilities
    baseline: Probabilities
    goals: Probabilities | None
    outcome: int  # home, draw, away


@dataclass(frozen=True)
class PerformanceSource:
    champion: ModelRef | None
    goals: ModelRef | None
    matches: Sequence[Measured]
    scope: Scope


class UpcomingQueries(Protocol):
    def upcoming_fixtures(
        self,
        after: datetime,
        until: datetime,
        league_id: int | None,
        key: Key | None,
        limit: int,
    ) -> tuple[list[UpcomingRow], Scope]:
        """Scheduled matches with after < kickoff <= until, by kickoff and id."""
        ...

    def performance(self) -> PerformanceSource: ...

    def card_performance(self) -> CardPerformanceSource: ...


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
class Scoreline:
    home: int
    away: int
    probability: float


@dataclass(frozen=True)
class ChampionNumbers:
    model_version: str
    family: str
    probabilities: Outcomes


@dataclass(frozen=True)
class GoalsNumbers:
    model_version: str
    family: str
    probabilities: Outcomes
    expected_goals: Goals | None
    likeliest_scores: tuple[Scoreline, ...] | None
    over_2_5: float | None


@dataclass(frozen=True)
class UpcomingPrediction:
    computed_at: datetime
    published_at: datetime
    trained_through: datetime | None
    warnings: tuple[str, ...]
    champion: ChampionNumbers
    goals_model: GoalsNumbers | None
    clear_favourite: bool
    models_agree: bool | None


@dataclass(frozen=True)
class UpcomingItem:
    id: int
    kickoff_at: datetime
    league: Ref
    season: str
    home: Ref
    away: Ref
    prediction: UpcomingPrediction | None
    unavailable_reason: str | None
    cards: Cards | None


def _goals_numbers(found: StoredUpcoming) -> GoalsNumbers:
    scores = over = None
    if found.matrix is not None:
        scores = tuple(Scoreline(*s) for s in likeliest_scores(found.matrix))
        over = over_goals(found.matrix)
    goals = None if found.expected_goals is None else Goals(*found.expected_goals)
    return GoalsNumbers(
        found.version_id,
        found.family,
        Outcomes(*found.probabilities),
        goals,
        scores,
        over,
    )


def describe(stored: CountingRows) -> UpcomingPrediction | None:
    """None without the champion's prediction for the current kickoff."""
    champion, goals = stored.champion, stored.goals
    if champion is None:
        return None
    warnings = (*champion.warnings, *(goals.warnings if goals else ()))
    return UpcomingPrediction(
        computed_at=champion.computed_at,
        published_at=champion.published_at,
        trained_through=champion.trained_through,
        warnings=tuple(dict.fromkeys(warnings)),
        champion=ChampionNumbers(
            champion.version_id,
            champion.family,
            Outcomes(*champion.probabilities),
        ),
        goals_model=None if goals is None else _goals_numbers(goals),
        clear_favourite=clear_favourite(champion.probabilities),
        models_agree=(
            None
            if goals is None
            else models_agree(champion.probabilities, goals.probabilities)
        ),
    )


def _item(row: UpcomingRow) -> UpcomingItem:
    prediction = reason = None
    if row.competition not in _MODELLED:
        reason = "competition_not_modelled"
    else:
        prediction = describe(row.stored) if row.stored else None
        if prediction is None:
            rescheduled = row.stored is not None and row.stored.rescheduled
            reason = "kickoff_changed" if rescheduled else "not_computed"
    return UpcomingItem(
        row.id,
        row.kickoff_at,
        row.league,
        row.season,
        row.home,
        row.away,
        prediction,
        reason,
        describe_cards(row.cards) if row.cards else None,
    )


def _position(key: Key) -> Key:
    try:
        kickoff = datetime.fromisoformat(key[0])
    except ValueError:
        raise InvalidCursor from None
    if kickoff.tzinfo is None:
        raise InvalidCursor
    return key


class ListUpcoming:
    def __init__(self, queries: UpcomingQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(
        self, league_id: int | None, cursor: str | None, limit: int
    ) -> Page[UpcomingItem]:
        bound = {"league": league_id}
        key = None
        if cursor is not None:
            key = _position(decode_cursor(cursor, _KIND, bound))
        now = self._clock()
        rows, scope = self._queries.upcoming_fixtures(
            now, now + HORIZON, league_id, key, limit + 1
        )
        found = page(
            rows,
            limit,
            lambda row: (row.kickoff_at.isoformat(), row.id),
            _KIND,
            bound,
            scope,
            now,
        )
        return Page(
            tuple(map(_item, found.items)),
            found.next_cursor,
            found.as_of,
            found.source,
            found.freshness,
        )


@dataclass(frozen=True)
class Scores:
    hits: int | None
    log_loss: float | None
    brier: float | None


@dataclass(frozen=True)
class ModelScores(Scores):
    model_version: str
    family: str


@dataclass(frozen=True)
class Performance:
    matches: int
    enough_sample: bool
    champion: ModelScores | None
    goals_model: ModelScores | None
    league_frequencies: Scores
    as_of: datetime | None
    source: tuple[str, ...]
    freshness: Freshness


def _scores(
    matches: Sequence[Measured], of: Callable[[Measured], Probabilities]
) -> Scores:
    """Means over the matches; without any, unknown rather than zero."""
    if not matches:
        return Scores(None, None, None)
    found = [(of(m), m.outcome) for m in matches]
    return Scores(
        hits=sum(favourite(p) == outcome for p, outcome in found),
        log_loss=sum(log_loss(p, outcome) for p, outcome in found) / len(found),
        brier=sum(brier(p, outcome) for p, outcome in found) / len(found),
    )


def _model_scores(ref: ModelRef, scores: Scores) -> ModelScores:
    return ModelScores(
        scores.hits, scores.log_loss, scores.brier, ref.model_version, ref.family
    )


class GetPerformance:
    def __init__(self, queries: UpcomingQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    def execute(self) -> Performance:
        found = self._queries.performance()
        matches = found.matches
        champion = goals = None
        if found.champion:
            scores = _scores(matches, lambda m: m.champion)
            champion = _model_scores(found.champion, scores)
        if found.goals:
            # Only over rows that have it: with a goals model, every one does.
            having = [m for m in matches if m.goals is not None]
            scores = _scores(having, lambda m: m.goals or ())
            goals = _model_scores(found.goals, scores)
        return Performance(
            matches=len(matches),
            enough_sample=len(matches) >= ENOUGH_MATCHES,
            champion=champion,
            goals_model=goals,
            league_frequencies=_scores(matches, lambda m: m.baseline),
            as_of=found.scope.observed_at,
            source=found.scope.sources,
            freshness=freshness_of(found.scope, self._clock()),
        )
