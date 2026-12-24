"""M2: log-link Poisson goals with attack, defence and home advantage per league.

log(home) = mu + advantage + attack[h] - defence[a]
log(away) = mu + attack[a] - defence[h]

At the start of a block everything is fitted. Then, once per match day, attack and
defence are refitted with the results known at the earliest cutoff of that day;
mu and the home advantage stay as they were. Ridge only on the strengths, so a
team without matches is neutral, and older matches weigh less.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime

import numpy as np

from src.ml.baselines.contract import (
    Match,
    NotConverged,
    Params,
    Prediction,
    first_cutoff,
)
from src.ml.baselines.score_matrix import (
    clip_rho,
    outcome_probabilities,
    score_matrix,
)

_GRADIENT_TOLERANCE = 1e-7
_ITERATIONS = 60
_LIMIT = 8.0  # a log-intensity parameter beyond this has no finite solution


def design(home: np.ndarray, away: np.ndarray, teams: int) -> np.ndarray:
    """Columns mu, advantage, attack, defence; home rows first, then away rows."""
    n = len(home)
    x = np.zeros((2 * n, 2 + 2 * teams))
    first, second = np.arange(n), np.arange(n, 2 * n)
    x[:, 0] = 1
    x[first, 1] = 1
    x[first, 2 + home] = 1
    x[first, 2 + teams + away] = -1
    x[second, 2 + away] = 1
    x[second, 2 + teams + home] = -1
    return x


def objective(
    theta: np.ndarray,
    x: np.ndarray,
    y: np.ndarray,
    weights: np.ndarray,
    penalty: np.ndarray,
) -> tuple[float, np.ndarray]:
    """Weighted negative log-likelihood (without constants) plus ridge."""
    eta = x @ theta
    rate = np.exp(eta)
    value = weights @ (rate - y * eta) + 0.5 * penalty @ theta**2
    return float(value), x.T @ (weights * (rate - y)) + penalty * theta


def fit_poisson(
    x: np.ndarray,
    y: np.ndarray,
    weights: np.ndarray,
    ridge: float,
    *,
    start: np.ndarray | None = None,
    fixed: int = 0,
) -> np.ndarray:
    """Damped Newton. The first `fixed` parameters keep their starting value."""
    size = x.shape[1]
    penalty = np.r_[0.0, 0.0, np.full(size - 2, ridge)]
    theta = np.zeros(size) if start is None else start.copy()
    if start is None:
        theta[0] = np.log(max(float(weights @ y / weights.sum()), 0.1))
    free = slice(fixed, size)
    for _ in range(_ITERATIONS):
        value, gradient = objective(theta, x, y, weights, penalty)
        if np.abs(gradient[free]).max() < _GRADIENT_TOLERANCE:
            return theta
        part = x[:, free]
        hessian = (part * (weights * np.exp(x @ theta))[:, None]).T @ part
        hessian[np.diag_indices_from(hessian)] += penalty[free] + 1e-10
        try:
            step = np.linalg.solve(hessian, gradient[free])
        except np.linalg.LinAlgError as error:
            raise NotConverged("Poisson sin solución única") from error
        length = 1.0
        while True:
            trial = theta.copy()
            trial[free] -= length * step
            if np.abs(trial).max() <= _LIMIT:
                found, _ = objective(trial, x, y, weights, penalty)
                if found <= value + 1e-12 * abs(value):
                    break
            length /= 2
            if length < 1e-6:
                raise NotConverged("Poisson sin avance")
        theta = trial
    raise NotConverged("Poisson no converge")


def _known_time(match: Match) -> float:
    if match.known_at is None:
        raise ValueError("un resultado sin known_at no puede entrar en un ajuste")
    return match.known_at.timestamp()


class LeagueSample:
    """The matches of one league as arrays, teams indexed once."""

    def __init__(self, matches: Sequence[Match], teams: Sequence[int]) -> None:
        index = {team: i for i, team in enumerate(teams)}
        self.home = np.array([index[m.home] for m in matches], dtype=int)
        self.away = np.array([index[m.away] for m in matches], dtype=int)
        self.goals_home = np.array([m.goals_home for m in matches], dtype=float)
        self.goals_away = np.array([m.goals_away for m in matches], dtype=float)
        self.kickoff = np.array([m.kickoff.timestamp() for m in matches])
        self.known_at = np.array([_known_time(m) for m in matches])
        self.x = design(self.home, self.away, len(teams))
        self.y = np.r_[self.goals_home, self.goals_away]

    def at(
        self, when: datetime, half_life: float
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Design, goals and decay weights of what was known at `when`."""
        seen = self.known_at <= when.timestamp()
        age = (when.timestamp() - self.kickoff[seen]) / 86400
        weights = 0.5 ** (age / half_life)
        rows = np.r_[seen, seen]
        return self.x[rows], self.y[rows], np.r_[weights, weights]


class PoissonModel:
    name = "m2"

    def fit(
        self,
        history: Sequence[Match],
        block: Sequence[Match],
        hyper: Mapping[str, float],
    ) -> Params:
        start = first_cutoff(block)
        leagues: dict[str, Params | None] = {}
        failures: list[Params] = []
        for league in sorted({m.league for m in block}):
            targets = [m for m in block if m.league == league]
            results = [
                m
                for m in history
                if m.league == league
                and m.outcome is not None
                and m.known_at is not None
            ]
            teams = sorted({t for m in [*results, *targets] for t in (m.home, m.away)})
            sample = LeagueSample(results, teams)
            leagues[league] = self._league(
                sample, teams, targets, start, hyper, failures
            )
        return {"leagues": leagues, "failures": failures}

    def _league(
        self,
        sample: LeagueSample,
        teams: list[int],
        targets: Sequence[Match],
        start: datetime,
        hyper: Mapping[str, float],
        failures: list[Params],
    ) -> Params | None:
        league = targets[0].league
        ridge, half_life = hyper["ridge"], hyper["half_life"]
        x, y, weights = sample.at(start, half_life)
        try:
            if not len(y):
                raise NotConverged("sin datos de la liga")
            theta = fit_poisson(x, y, weights, ridge)
        except NotConverged as error:
            failures.append({"league": league, "day": None, "reason": str(error)})
            return None
        size = len(teams)
        days: dict[str, Params | None] = {}
        current = theta
        for day in sorted({m.day for m in targets}):
            cutoff = first_cutoff([m for m in targets if m.day == day])
            try:
                current = fit_poisson(
                    *sample.at(cutoff, half_life), ridge, start=current, fixed=2
                )
            except NotConverged as error:
                failures.append({"league": league, "day": day, "reason": str(error)})
                days[day] = None
                continue
            days[day] = {
                "attack": current[2 : 2 + size].tolist(),
                "defence": current[2 + size :].tolist(),
            }
        return {
            "teams": teams,
            "mu": float(theta[0]),
            "home": float(theta[1]),
            "days": days,
        }

    def predict(self, params: Params, match: Match) -> Prediction | None:
        league = params["leagues"].get(match.league)
        day = league and league["days"].get(match.day)
        if not day:
            return None
        index = {team: i for i, team in enumerate(league["teams"])}

        def strength(kind: str, team: int) -> float:
            return day[kind][index[team]] if team in index else 0.0

        home = float(
            np.exp(
                league["mu"]
                + league["home"]
                + strength("attack", match.home)
                - strength("defence", match.away)
            )
        )
        away = float(
            np.exp(
                league["mu"]
                + strength("attack", match.away)
                - strength("defence", match.home)
            )
        )
        rho = league.get("rho", 0.0)
        used = clip_rho(rho, home, away)
        matrix, omitted = score_matrix(home, away, used)
        return Prediction(
            outcome_probabilities(matrix),
            goals=(home, away),
            rho=used,
            omitted=omitted,
            flags=("rho_clipped",) if used != rho else (),
        )
