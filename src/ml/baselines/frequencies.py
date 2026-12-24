"""M0: previous outcome shares and mean goals of each league, shrunk to the pool."""

from collections.abc import Mapping, Sequence

from src.ml.baselines.contract import (
    Match,
    Params,
    Prediction,
    first_cutoff,
    known,
)

_UNIFORM = (1 / 3, 1 / 3, 1 / 3)


class Frequencies:
    name = "m0"

    def fit(
        self,
        history: Sequence[Match],
        block: Sequence[Match],
        hyper: Mapping[str, float],
    ) -> Params:
        rows = known(history, first_cutoff(block))
        strength = hyper["strength"]
        pooled = _summary(rows)
        leagues = {}
        for league in sorted({m.league for m in rows}):
            found = [m for m in rows if m.league == league]
            own = _summary(found)
            leagues[league] = {
                key: [
                    (len(found) * own[key][i] + strength * pooled[key][i])
                    / (len(found) + strength)
                    for i in range(len(own[key]))
                ]
                for key in own
            }
        return {"leagues": leagues, "pooled": pooled if rows else None}

    def predict(self, params: Params, match: Match) -> Prediction:
        found = params["leagues"].get(match.league) or params["pooled"]
        if found is None:
            return Prediction(_UNIFORM, flags=("no_history",))
        home, away = found["goals"]
        return Prediction(tuple(found["shares"]), goals=(home, away))


def _summary(rows: Sequence[Match]) -> dict[str, list[float]]:
    if not rows:
        return {"shares": list(_UNIFORM), "goals": [0.0, 0.0]}
    n = len(rows)
    return {
        "shares": [sum(m.outcome == c for m in rows) / n for c in range(3)],
        "goals": [
            sum(m.goals_home or 0 for m in rows) / n,
            sum(m.goals_away or 0 for m in rows) / n,
        ],
    }
