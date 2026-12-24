"""Turn what the repository read into what the models see."""

from collections.abc import Mapping, Sequence
from functools import cache
from typing import Any

from sqlalchemy import Engine

from src.adapters.db.feature_store import Stored
from src.analytics.cohort import COHORT, Opening
from src.domain.feature_schema import FeatureSchema
from src.domain.features import (
    EloParameters,
    FeatureRow,
    build_features,
    result_known_at,
)
from src.ml.baselines.contract import Data, Match
from src.ml.sufficiency import sufficient_features
from src.pipelines.features.load import compute_features, load_features


def assemble(
    inputs: Stored,
    built: Sequence[FeatureRow],
    values: Mapping[int, Mapping[str, Any]],
    labels: Mapping[int, tuple[int, int]],
    active: Sequence[str],
    *,
    opening: Opening | None = None,
) -> Data:
    """Readable seasons only: anything else is rejected before it is used."""
    for request in inputs.requests:
        COHORT.require_open(request.season, opening)
    roles = {s.label: s.role.value for s in COHORT.seasons}
    requests = {r.fixture_id: r for r in inputs.requests}
    known_at = result_known_at(inputs.revisions)
    matches = []
    for row in built:
        fixture = row.fixture_id
        request = requests[fixture]
        previous = inputs.calendar.get((request.league, str(int(request.season) - 1)))
        labelled = fixture in labels and fixture in known_at
        home, away = labels[fixture] if labelled else (None, None)
        matches.append(
            Match(
                fixture_id=fixture,
                league=request.league,
                season=request.season,
                split=roles[request.season],
                home=request.home,
                away=request.away,
                kickoff=request.kickoff,
                cutoff=row.cutoff,
                known_at=known_at[fixture] if labelled else None,
                goals_home=home,
                goals_away=away,
                features=values[fixture],
                new_team=previous is not None
                and not {request.home, request.away} <= previous,
                input_hash=row.input_hash,
            )
        )
    matches.sort(key=lambda m: (m.kickoff, m.fixture_id))
    # The same coverage rule and rows as the dataset manifest (S04).
    names = sufficient_features(
        [{"split": m.split, **m.features} for m in matches if m.outcome is not None],
        active,
    )

    @cache
    def differences(elo: EloParameters) -> Mapping[int, float]:
        found = build_features(
            inputs.revisions, inputs.calendar, inputs.requests, elo=elo
        )
        return {r.fixture_id: float(r.values["elo_diff"] or 0.0) for r in found}

    return Data(tuple(matches), differences, names, tuple(active))


def load_data(engine: Engine, schema: FeatureSchema) -> Data:
    loaded = load_features(engine, schema)
    return assemble(
        loaded.inputs, loaded.built, loaded.values, loaded.labels, schema.active
    )


def load_opened_data(engine: Engine, schema: FeatureSchema, opening: Opening) -> Data:
    """The open seasons and the opened one, computed in memory. Writes nothing."""
    loaded = compute_features(engine, schema, opening)
    return assemble(
        loaded.inputs,
        loaded.built,
        loaded.values,
        loaded.labels,
        schema.active,
        opening=opening,
    )
