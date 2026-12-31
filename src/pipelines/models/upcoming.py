"""Predict the matches of the next days with the registered versions.

The fit is the one of the walk-forward evaluation, over every result known at the
calculation instant. Nothing is tuned, chosen or scored here. It lives outside
data.py and src/ml, whose bytes identify the registered model code.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import cache

from threadpoolctl import threadpool_limits

from src.application.model_registry import RegistryError
from src.application.ports import (
    PHASE,
    TARGET,
    ModelState,
    ModelVersion,
    UpcomingCandidate,
    UpcomingInputs,
    UpcomingPrediction,
    UpcomingSourcePort,
    UpcomingStorePort,
)
from src.domain.features import (
    FEATURE_VERSION,
    EloParameters,
    ResultRevision,
    build_features,
    result_known_at,
)
from src.domain.upcoming import match_warnings, skip_reason
from src.ml.baselines.contract import (
    Data,
    Match,
    NotConverged,
    Params,
    Prediction,
    first_cutoff,
    known,
    predict_match,
)
from src.ml.baselines.score_matrix import score_matrix
from src.ml.evaluation.walk import default_models
from src.pipelines.manifest import sha256

# Boosting and the feature model need features that future matches do not have.
_SERVABLE = ("m0", "m1", "m2", "m3")
_GOALS_FAMILY = "m3"


@dataclass(frozen=True)
class Skipped:
    fixture_id: int
    home_name: str
    away_name: str
    kickoff: datetime
    reason: str
    detail: str = ""


@dataclass(frozen=True)
class Computed:
    rows: tuple[UpcomingPrediction, ...]
    skipped: tuple[Skipped, ...]
    versions: tuple[ModelVersion, ...]  # champion first
    matches: Mapping[int, UpcomingCandidate]  # the predicted ones


def registered(versions: Sequence[ModelVersion]) -> tuple[ModelVersion, ...]:
    """The pre-match champion and the M3 of the same evaluation."""
    pre_match = [v for v in versions if (v.target, v.phase) == (TARGET, PHASE)]
    champion = next((v for v in pre_match if v.state is ModelState.CHAMPION), None)
    if champion is None:
        raise RegistryError("No hay campeón previo al partido.")
    goals = next(
        (
            v
            for v in pre_match
            if v.family == _GOALS_FAMILY
            and v.evaluation_sha256 == champion.evaluation_sha256
        ),
        None,
    )
    if goals is None:
        raise RegistryError("No está registrado el M3 de la evaluación del campeón.")
    if champion.family not in _SERVABLE:
        raise RegistryError(
            f"El campeón {champion.version_id} no puede predecir partidos futuros."
        )
    found = (
        (champion,) if champion.version_id == goals.version_id else (champion, goals)
    )
    if any(v.feature_version != FEATURE_VERSION for v in found):
        raise RegistryError("Las versiones usan otras features que las del código.")
    return found


def _final_scores(
    revisions: Sequence[ResultRevision],
) -> dict[int, tuple[int, int]]:
    latest: dict[int, ResultRevision] = {}
    for revision in sorted(revisions, key=lambda r: r.order):
        latest[revision.fixture_id] = revision
    return {
        fixture: (r.goals_home, r.goals_away)
        for fixture, r in latest.items()
        if r.finished and r.goals_home is not None and r.goals_away is not None
    }


def assemble(inputs: UpcomingInputs) -> Data:
    """Every league match, with only the results known at the instant."""
    revisions = [r for r in inputs.revisions if r.available_at <= inputs.instant]
    scores = _final_scores(revisions)
    known_at = result_known_at(revisions)
    requests = {r.fixture_id: r for r in inputs.requests}
    matches = []
    for row in build_features(revisions, inputs.calendar, inputs.requests):
        request = requests[row.fixture_id]
        when = known_at.get(row.fixture_id)
        labelled = (
            row.fixture_id in scores and when is not None and when <= inputs.instant
        )
        home, away = scores[row.fixture_id] if labelled else (None, None)
        matches.append(
            Match(
                fixture_id=row.fixture_id,
                league=request.league,
                season=request.season,
                split="fit",
                home=request.home,
                away=request.away,
                kickoff=request.kickoff,
                cutoff=row.cutoff,
                known_at=when if labelled else None,
                goals_home=home,
                goals_away=away,
                features={},
                input_hash=row.input_hash,
            )
        )
    matches.sort(key=lambda m: (m.kickoff, m.fixture_id))

    @cache
    def differences(elo: EloParameters) -> Mapping[int, float]:
        found = build_features(revisions, inputs.calendar, inputs.requests, elo=elo)
        return {r.fixture_id: float(r.values["elo_diff"] or 0.0) for r in found}

    return Data(tuple(matches), differences, ())


def predict_block(
    data: Data,
    block: Sequence[Match],
    version: ModelVersion,
    fallback: Mapping[str, float],
) -> tuple[dict[int, Prediction], dict[int, Prediction]]:
    """The version's predictions and the league frequencies (M0) of the same fit."""
    models = default_models(data)
    with threadpool_limits(limits=1):
        frequencies = models["m0"].fit(data.matches, block, fallback)
        params: Params
        try:
            params = models[version.family].fit(
                data.matches, block, version.hyperparameters
            )
        except NotConverged as error:
            params = {"fallback": str(error)}
        found = {
            m.fixture_id: predict_match(
                models[version.family], params, models["m0"], frequencies, m
            )
            for m in block
        }
    baseline = {m.fixture_id: models["m0"].predict(frequencies, m) for m in block}
    return found, {k: v for k, v in baseline.items() if v is not None}


def _inputs_sha256(inputs: UpcomingInputs, used: Sequence[Match]) -> str:
    results = [
        [
            m.fixture_id,
            m.league,
            m.season,
            m.home,
            m.away,
            m.kickoff.isoformat(),
            None if m.known_at is None else m.known_at.isoformat(),
            m.goals_home,
            m.goals_away,
        ]
        for m in used
    ]
    calendar = sorted([*key, sorted(teams)] for key, teams in inputs.calendar.items())
    return sha256(json.dumps([results, calendar]))


class _Fit:
    """What one calculation shares between its rows."""

    def __init__(
        self, inputs: UpcomingInputs, data: Data, block: Sequence[Match]
    ) -> None:
        self.inputs = inputs
        self.used = known(data.matches, first_cutoff(block))
        self.sha256 = _inputs_sha256(inputs, self.used)
        self.team_matches: dict[int, int] = {}
        self.through = {}
        self.count: dict[str, int] = {}
        for match in self.used:
            for team in (match.home, match.away):
                self.team_matches[team] = self.team_matches.get(team, 0) + 1
            self.count[match.league] = self.count.get(match.league, 0) + 1
            # In kickoff order: the last one stays.
            self.through[match.league] = match.kickoff

    def row(
        self,
        match: Match,
        version: ModelVersion,
        found: Prediction,
        baseline: Prediction,
        code_revision: str | None,
    ) -> UpcomingPrediction:
        rho = matrix = tail = None
        if found.goals and found.rho is not None:
            grid, tail = score_matrix(*found.goals, found.rho)
            rho, matrix = found.rho, grid.tolist()
        warnings = match_warnings(
            match.league in self.inputs.overdue_leagues,
            (
                self.team_matches.get(match.home, 0),
                self.team_matches.get(match.away, 0),
            ),
        )
        return UpcomingPrediction(
            fixture_id=match.fixture_id,
            version_id=version.version_id,
            computed_at=self.inputs.instant,
            kickoff_at=match.kickoff,
            probabilities=found.probabilities,
            baseline=baseline.probabilities,
            expected_goals=found.goals,
            rho=rho,
            matrix=matrix,
            tail=tail,
            trained_through=self.through.get(match.league),
            trained_matches=self.count.get(match.league, 0),
            inputs_sha256=self.sha256,
            code_revision=code_revision,
            warnings=(*warnings, *found.flags),
        )


def sorted_out(
    candidates: Sequence[UpcomingCandidate], instant: datetime
) -> tuple[dict[int, UpcomingCandidate], list[Skipped]]:
    """The matches to predict, by kickoff, and why the others are not."""
    predicted, skipped = {}, []
    for found in sorted(candidates, key=lambda c: (c.kickoff, c.fixture_id)):
        reason = skip_reason(
            found.status, found.kickoff, found.stage, found.has_score, instant
        )
        if reason is None:
            predicted[found.fixture_id] = found
        else:
            detail = found.status if reason == "not_scheduled" else ""
            skipped.append(skipped_match(found, reason, detail))
    return predicted, skipped


def skipped_match(match: UpcomingCandidate, reason: str, detail: str = "") -> Skipped:
    return Skipped(
        match.fixture_id,
        match.home_name,
        match.away_name,
        match.kickoff,
        reason,
        detail,
    )


def compute(inputs: UpcomingInputs, *, code_revision: str | None) -> Computed:
    versions = registered(inputs.versions)
    matches, skipped = sorted_out(inputs.candidates, inputs.instant)
    rows: list[UpcomingPrediction] = []
    if matches:
        data = assemble(inputs)
        block = tuple(m for m in data.matches if m.fixture_id in matches)
        fitted = {m.fixture_id for m in block}
        skipped += [
            skipped_match(found, "not_in_fit_data")
            for fixture_id, found in matches.items()
            if fixture_id not in fitted
        ]
        matches = {k: v for k, v in matches.items() if k in fitted}
    if matches:
        fit = _Fit(inputs, data, block)
        for version in versions:
            found, baseline = predict_block(
                data, block, version, versions[0].fallback_hyperparameters
            )
            rows += [
                fit.row(
                    m,
                    version,
                    found[m.fixture_id],
                    baseline[m.fixture_id],
                    code_revision,
                )
                for m in block
            ]
    rows.sort(key=lambda r: (r.kickoff_at, r.fixture_id))
    return Computed(tuple(rows), tuple(skipped), versions, matches)


def run(
    source: UpcomingSourcePort,
    store: UpcomingStorePort,
    *,
    write: bool,
    code_revision: str | None,
) -> tuple[Computed, dict[int, str]]:
    """Compute and, only with write, store. Returns what the store refused."""
    found = compute(source.read(), code_revision=code_revision)
    refused = store.append(found.rows) if write and found.rows else {}
    return found, refused
