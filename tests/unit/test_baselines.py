"""The five baselines one by one. All data is synthetic."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from src.domain.features import EloParameters
from src.ml.baselines import poisson as poisson_module
from src.ml.baselines.contract import Data, Match, NotConverged, predict_match
from src.ml.baselines.dixon_coles import DixonColes, fit_rho
from src.ml.baselines.elo import EloModel
from src.ml.baselines.frequencies import Frequencies
from src.ml.baselines.logistic import FeatureLogistic
from src.ml.baselines.poisson import (
    LeagueSample,
    PoissonModel,
    design,
    fit_poisson,
    objective,
)
from src.ml.baselines.score_matrix import rho_bounds
from tests.synthetic_models import world

WHEN = datetime(2023, 9, 1, 14, tzinfo=UTC)


def match(fixture, score=(1, 0), *, league="39", home=1, away=2, days=0, **options):
    kickoff = WHEN + timedelta(days=days)
    goals = score or (None, None)
    return Match(
        fixture_id=fixture,
        league=league,
        season="2023",
        split="validation",
        home=home,
        away=away,
        kickoff=kickoff,
        cutoff=kickoff - timedelta(hours=1),
        known_at=None if score is None else kickoff + timedelta(hours=24),
        goals_home=goals[0],
        goals_away=goals[1],
        features={},
        **options,
    )


def test_frequencies_shrink_each_league_toward_the_pooled_shares():
    history = [match(1, (1, 0)), match(2, (2, 0)), match(3, (0, 0))]
    history += [match(4, (0, 1), league="140")]
    target = match(9, None, days=30)
    model = Frequencies()
    params = model.fit(history, [target], {"strength": 4.0})
    # Pooled H, D, A are 2/4, 1/4, 1/4; league 39 has 2, 1 and 0 of 3 matches.
    found = model.predict(params, target)
    assert found.probabilities == pytest.approx(((2 + 2) / 7, (1 + 1) / 7, 1 / 7))
    assert found.goals == pytest.approx(((3 + 4 * 3 / 4) / 7, (0 + 4 / 4) / 7))
    unknown = model.predict(params, match(10, None, league="61"))
    assert unknown.probabilities == pytest.approx((0.5, 0.25, 0.25))


def test_frequencies_use_only_results_known_at_the_block_cutoff():
    target = match(9, None, days=0, home=3, away=4)
    later = match(1, (5, 0), days=-0.5)  # its result arrives after the cutoff
    params = Frequencies().fit([later], [target], {"strength": 4.0})
    found = Frequencies().predict(params, target)
    assert found.probabilities == pytest.approx((1 / 3, 1 / 3, 1 / 3))
    assert "no_history" in found.flags


def test_elo_shares_by_hand():
    """One feature, so the fit reproduces the shares of two groups."""
    scores = [(1, 0)] * 6 + [(0, 0)] * 2 + [(0, 1)] * 2
    scores += [(1, 0)] * 2 + [(0, 0)] * 2 + [(0, 1)] * 6
    history = [match(n, s, days=-40 + n) for n, s in enumerate(scores)]
    target = match(99, None, days=0)
    diffs = {n: 100.0 if n < 10 else -100.0 for n in range(20)} | {99: 100.0}
    data = Data((*history, target), lambda _: diffs, ())
    model = EloModel(data)
    params = model.fit(history, [target], {"k": 20.0, "home_advantage": 60.0})
    assert model.predict(params, target).probabilities == pytest.approx(
        (0.6, 0.2, 0.2), abs=2e-3
    )


def test_elo_needs_the_three_outcomes():
    history = [match(n, (1, 0), days=-20 + n) for n in range(5)]
    data = Data(tuple(history), lambda _: dict.fromkeys(range(5), 0.0), ())
    with pytest.raises(NotConverged):
        EloModel(data).fit(history, [match(9, None)], EloParameters().__dict__)


def test_logistic_imputes_train_medians_and_flags_missing_features():
    data = world()
    history = [m for m in data.matches if m.outcome is not None]
    block = [m for m in data.matches if m.split == "validation" and m.month == 9]
    model = FeatureLogistic(data)
    params = model.fit(history, block, {"c": 0.1})
    assert params["features"] == list(data.features)
    assert len(params["coef"][0]) == 2 * len(data.features)
    name = next(n for n in data.features if n.endswith("points_avg_5"))
    train = [
        m.features[name]
        for m in history
        if m.split == "train" and m.features[name] is not None
    ]
    assert params["medians"][name] == np.median(train)
    empty = replace(block[0], features=dict.fromkeys(data.features))
    found = model.predict(params, empty)
    assert "imputed_features" in found.flags
    assert sum(found.probabilities) == pytest.approx(1)


def test_the_poisson_gradient_matches_finite_differences():
    generator = np.random.default_rng(0)
    home = generator.integers(0, 4, 30)
    away = (home + 1 + generator.integers(0, 3, 30)) % 4
    x = design(home, away, 4)
    y = generator.poisson(1.3, 60).astype(float)
    w = generator.uniform(0.2, 1, 60)
    penalty = np.r_[0.0, 0.0, np.full(8, 3.0)]
    theta = generator.normal(0, 0.3, 10)
    _, gradient = objective(theta, x, y, w, penalty)
    step = 1e-6
    numeric = [
        (
            objective(theta + step * e, x, y, w, penalty)[0]
            - objective(theta - step * e, x, y, w, penalty)[0]
        )
        / (2 * step)
        for e in np.eye(10)
    ]
    assert gradient == pytest.approx(numeric, abs=1e-5)


def test_poisson_recovers_simulated_strengths():
    generator = np.random.default_rng(5)
    teams = 6
    attack = np.linspace(-0.4, 0.4, teams)
    defence = generator.permutation(np.linspace(-0.3, 0.3, teams))
    home = np.array([h for h in range(teams) for a in range(teams) if h != a] * 80)
    away = np.array([a for h in range(teams) for a in range(teams) if h != a] * 80)
    y = np.r_[
        generator.poisson(np.exp(0.1 + 0.3 + attack[home] - defence[away])),
        generator.poisson(np.exp(0.1 + attack[away] - defence[home])),
    ].astype(float)
    theta = fit_poisson(design(home, away, teams), y, np.ones(len(y)), ridge=0.1)
    assert theta[0] == pytest.approx(0.1, abs=0.08)
    assert theta[1] == pytest.approx(0.3, abs=0.08)
    assert theta[2 : 2 + teams] == pytest.approx(attack, abs=0.1)
    assert theta[2 + teams :] == pytest.approx(defence, abs=0.1)


def test_poisson_reports_a_fit_without_a_solution():
    x = design(np.array([0]), np.array([1]), 2)
    with pytest.raises(NotConverged):  # no goals at all: the intercept diverges
        fit_poisson(x, np.zeros(2), np.ones(2), ridge=1.0)


def _september(data):
    return [
        m
        for m in data.matches
        if m.split == "validation" and m.month == 9 and m.league == "39"
    ]


def test_a_new_team_has_neutral_strength():
    data = world()
    history = [m for m in data.matches if m.outcome is not None]
    block = _september(data)
    model = PoissonModel()
    params = model.fit(history, block, {"ridge": 3.0, "half_life": 180.0})
    league = params["leagues"]["39"]
    newcomer = replace(block[0], home=999, away=998)
    found = model.predict(params, newcomer)
    mu, advantage = league["mu"], league["home"]
    assert found.goals == pytest.approx((np.exp(mu + advantage), np.exp(mu)))


def test_poisson_without_league_data_has_no_prediction():
    target = match(9, None)
    model = PoissonModel()
    params = model.fit([], [target], {"ridge": 3.0, "half_life": 180.0})
    assert model.predict(params, target) is None
    assert params["failures"] == [
        {"league": "39", "day": None, "reason": "sin datos de la liga"}
    ]
    fallback = Frequencies()
    found = predict_match(
        model,
        params,
        fallback,
        fallback.fit([], [target], {"strength": 1.0}),
        target,
    )
    assert "fallback_m0" in found.flags


@pytest.mark.parametrize("bad", [(np.nan, 0.5, 0.5), (-0.1, 0.6, 0.5), (0.2, 0.2, 0.2)])
def test_an_invalid_prediction_falls_back_to_m0(bad):
    class Broken(Frequencies):
        def predict(self, params, target):
            return replace(super().predict(params, target), probabilities=bad)

    fallback = Frequencies()
    params = fallback.fit([], [match(1, None)], {"strength": 1.0})
    found = predict_match(Broken(), params, fallback, params, match(1, None))
    assert found.flags[-1] == "fallback_m0"
    assert found.probabilities == pytest.approx((1 / 3,) * 3)


def test_a_failed_block_fit_falls_back_to_m0():
    fallback = Frequencies()
    params = fallback.fit([], [match(1, None)], {"strength": 1.0})
    found = predict_match(
        PoissonModel(), {"fallback": "x"}, fallback, params, match(1, None)
    )
    assert found.flags[-1] == "fallback_m0"


def test_rho_maximises_the_likelihood_inside_the_bounds():
    generator = np.random.default_rng(2)
    n, lh, la, true = 40000, 1.4, 1.1, -0.12
    from src.ml.baselines.score_matrix import score_matrix

    matrix, _ = score_matrix(lh, la, true)
    cells = generator.choice(matrix.size, n, p=(matrix / matrix.sum()).ravel())
    gh, ga = np.unravel_index(cells, matrix.shape)
    rho = fit_rho(gh, ga, np.full(n, lh), np.full(n, la), np.ones(n))
    assert rho == pytest.approx(true, abs=0.02)
    low, high = rho_bounds(lh, la)
    assert low < rho < high


def test_dixon_coles_shares_the_intensities_of_poisson():
    data = world()
    history = [m for m in data.matches if m.outcome is not None]
    block = _september(data)
    hyper = {"ridge": 3.0, "half_life": 180.0}
    poisson, coles = PoissonModel(), DixonColes()
    plain = poisson.fit(history, block, hyper)
    adjusted = coles.fit(history, block, hyper)
    assert adjusted["leagues"]["39"]["days"] == plain["leagues"]["39"]["days"]
    rho = adjusted["leagues"]["39"]["rho"]
    assert rho != 0
    a, b = poisson.predict(plain, block[0]), coles.predict(adjusted, block[0])
    assert a.goals == b.goals and a.rho == 0 and b.rho == pytest.approx(rho)
    assert a.probabilities != b.probabilities
    restored = json.loads(json.dumps(adjusted))
    assert coles.predict(restored, block[0]) == b


def test_the_half_life_favours_recent_matches():
    old = [match(n, (1, 3), days=-400 + n) for n in range(6)]
    new = [match(10 + n, (3, 1), days=-20 + n) for n in range(6)]
    target = match(99, None)
    model = PoissonModel()

    def home_goals(half_life):
        params = model.fit(old + new, [target], {"ridge": 1.0, "half_life": half_life})
        return model.predict(params, target).goals[0]

    assert home_goals(30.0) > home_goals(3000.0)


def test_a_match_day_that_does_not_converge_uses_m0_and_is_recorded(monkeypatch):
    data = world()
    history = [m for m in data.matches if m.outcome is not None]
    block = _september(data)
    original = poisson_module.fit_poisson

    def failing(*args, **options):
        if options.get("fixed"):  # only the daily refits
            raise NotConverged("forzado")
        return original(*args, **options)

    monkeypatch.setattr(poisson_module, "fit_poisson", failing)
    model = PoissonModel()
    params = model.fit(history, block, {"ridge": 3.0, "half_life": 180.0})
    days = sorted({m.day for m in block})
    assert [(f["day"], f["reason"]) for f in params["failures"]] == [
        (day, "forzado") for day in days
    ]
    assert model.predict(params, block[0]) is None
    m0 = Frequencies()
    found = predict_match(
        model, params, m0, m0.fit(history, block, {"strength": 10.0}), block[0]
    )
    assert "fallback_m0" in found.flags


def test_a_league_sample_rejects_a_match_without_a_known_time():
    match = replace(world(leagues=("39",)).matches[0], known_at=None)
    with pytest.raises(ValueError, match="known_at"):
        LeagueSample([match], sorted((match.home, match.away)))
