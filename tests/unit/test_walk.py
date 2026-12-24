"""The whole walk-forward evaluation on the synthetic world."""

import json
import math
from dataclasses import replace
from datetime import timedelta, timezone

import pytest

from src.ml.baselines.contract import NotConverged, predict_match
from src.ml.baselines.elo import EloModel
from src.ml.evaluation.walk import (
    TUNING_MONTHS,
    Grids,
    build_blocks,
    default_models,
    evaluate,
)
from src.pipelines.models.summary import summarise
from tests.synthetic_models import inputs, world

GRIDS = Grids(
    frequencies=({"strength": 100.0}, {"strength": 10.0}),
    elo=(
        {"k": 20.0, "home_advantage": 60.0},
        {"k": 40.0, "home_advantage": 60.0},
    ),
    poisson=(
        {"ridge": 10.0, "half_life": 365.0},
        {"ridge": 3.0, "half_life": 180.0},
    ),
    logistic=({"c": 0.01}, {"c": 0.1}),
)
NAMES = ("m0", "m1", "m2", "m3", "m4")


def run(**options):
    data = world(**options)
    return data, evaluate(data, GRIDS)


@pytest.fixture(scope="module")
def base():
    return run()


def test_blocks_are_the_six_tuning_months_and_the_validation_months(base):
    data, _ = base
    blocks = build_blocks(data)
    tuning = [b for b in blocks if b.kind == "tuning"]
    assert [b.month for b in tuning] == list(TUNING_MONTHS)
    assert {m.split for b in tuning for m in b.targets} == {"train"}
    comparison = [b for b in blocks if b.kind == "comparison"]
    assert comparison[0].month == "2023-08" and comparison[-1].month == "2024-06"
    assert {m.split for b in comparison for m in b.targets} == {"validation"}


def test_the_summary_matches_a_plain_recomputation(base):
    data, result = base
    summary = summarise(data.matches, result)
    found = {m.fixture_id: m for m in data.matches}
    previous = {
        league: {
            team
            for m in data.matches
            if m.league == league and m.split == "train"
            for team in (m.home, m.away)
        }
        for league in ("39", "140")
    }

    def scores(shares, ids):
        rows = [(shares[i], found[i].outcome) for i in ids]
        loss = sum(-math.log(p[y]) for p, y in rows) / len(rows)
        square = sum((p[k] - (k == y)) ** 2 for p, y in rows for k in range(3))
        return pytest.approx((loss, square / len(rows)))

    for name in NAMES:
        raw = {
            i: p.probabilities
            for i, p in result.predictions[name].items()
            if found[i].split == "validation"
        }
        groups = {
            "all": list(raw),
            "39": [i for i in raw if found[i].league == "39"],
            "140": [i for i in raw if found[i].league == "140"],
            "new_teams": [
                i
                for i in raw
                if not {found[i].home, found[i].away} <= previous[found[i].league]
            ],
        }
        assert set(summary.official[name]) == set(groups)
        for key, ids in groups.items():
            actual = summary.official[name][key]
            assert actual.log_loss.n == len(ids) > 0
            assert (actual.log_loss.value, actual.brier.value) == scores(raw, ids)
        scaled = summary.calibrated[name]
        assert (scaled.log_loss.value, scaled.brier.value) == scores(
            result.calibrated[name], raw
        )
        for column, outcome in enumerate("HDA"):
            bins = summary.reliability[name][outcome]
            assert sum(b.n for b in bins) == len(raw)
            assert sum(b.n * b.predicted for b in bins) == pytest.approx(
                sum(p[column] for p in raw.values())
            )
            assert sum(b.n * b.observed for b in bins) == pytest.approx(
                sum(found[i].outcome == column for i in raw)
            )
    for name in ("m0", "m2", "m3"):
        pairs = [
            (goals, expected)
            for i, p in result.predictions[name].items()
            if found[i].split == "validation"
            for goals, expected in zip(
                (found[i].goals_home, found[i].goals_away), p.goals, strict=True
            )
        ]
        n = len(pairs)
        actual = summary.goals[name]
        assert actual.n == n
        assert (actual.mae.value, actual.rmse.value, actual.deviance.value) == (
            pytest.approx(sum(abs(g - e) for g, e in pairs) / n),
            pytest.approx(math.sqrt(sum((g - e) ** 2 for g, e in pairs) / n)),
            pytest.approx(
                sum(2 * ((g * math.log(g / e) if g else 0) - g + e) for g, e in pairs)
                / n
            ),
        )


def _in_another_zone(data, hours):
    zone = timezone(timedelta(hours=hours))
    return replace(
        data,
        matches=tuple(
            replace(m, kickoff=m.kickoff.astimezone(zone)) for m in data.matches
        ),
    )


def test_intervals_do_not_depend_on_the_time_zone_of_the_kickoffs(base):
    data, result = base
    expected = summarise(data.matches, result)
    for hours in range(-23, 24):  # some offset splits any match day in two
        found = summarise(_in_another_zone(data, hours).matches, result)
        assert found.decision == expected.decision


def test_blocks_do_not_depend_on_the_time_zone_of_the_kickoffs(base):
    data, _ = base
    moved = _in_another_zone(data, -23)

    def ids(found):
        return [(b.key, [m.fixture_id for m in b.targets]) for b in build_blocks(found)]

    assert ids(moved) == ids(data)


def test_every_model_predicts_the_same_matches_with_coherent_shares(base):
    data, result = base
    expected = [m.fixture_id for b in build_blocks(data) for m in b.targets]
    for name in NAMES:
        assert list(result.predictions[name]) == expected
        for found in result.predictions[name].values():
            assert min(found.probabilities) >= 0
            assert abs(sum(found.probabilities) - 1) < 1e-9
            if found.omitted is not None:
                assert 0 <= found.omitted < 1e-6
    assert set(result.grid) == set(NAMES)
    assert len(result.grid["m2"]) == 2 and result.grid["m2"][0]["n"] > 0
    for name in ("m0", "m1", "m2", "m4"):
        best = min(result.grid[name], key=lambda row: row["log_loss"])
        assert result.hyperparameters[name] == best["hyperparameters"]
    assert result.hyperparameters["m3"] == result.hyperparameters["m2"]


def test_parameters_survive_a_json_round_trip(base):
    data, result = base
    by_id = {m.fixture_id: m for m in data.matches}
    block = build_blocks(data)[-1]
    models = default_models(data)
    for name in NAMES:
        params = json.loads(json.dumps(result.params[name][block.key]))
        m0 = json.loads(json.dumps(result.params["m0"][block.key]))
        for target in block.targets:
            again = predict_match(
                models[name], params, models["m0"], m0, by_id[target.fixture_id]
            )
            assert again == result.predictions[name][target.fixture_id]


def test_two_runs_give_the_same_result(base):
    _, result = base
    _, again = run()
    assert again == result


def _changed_after(result, other, data, known_at):
    """Fixtures predicted before the change was known must not move."""
    before = [
        m.fixture_id
        for b in build_blocks(data)
        for m in b.targets
        if m.cutoff < known_at
    ]
    assert before
    for name in NAMES:
        for fixture in before:
            assert result.predictions[name][fixture] == (
                other.predictions[name][fixture]
            ), (name, fixture)
            assert result.calibrated[name].get(fixture) == (
                other.calibrated[name].get(fixture)
            ), (name, fixture)


def _middle(data):
    """A league 39 match early in November 2023."""
    return next(
        m
        for m in data.matches
        if m.split == "validation" and m.month == 11 and m.league == "39"
    )


def test_a_later_result_changes_no_earlier_prediction_of_any_model(base):
    data, result = base
    changed = _middle(data)
    other_data, other = run(scores={changed.fixture_id: (9, 0)})
    _changed_after(result, other, data, changed.known_at)
    for name in NAMES:  # and it does reach what came after it
        assert any(
            result.predictions[name][f] != other.predictions[name][f]
            for f in result.predictions[name]
        ), name
    assert other.hyperparameters == result.hyperparameters


def test_block_parameters_ignore_results_inside_the_block(base):
    data, result = base
    changed = _middle(data)
    _, other = run(scores={changed.fixture_id: (9, 0)})
    key = "comparison-2023-11"
    for name in ("m0", "m1", "m4"):
        assert result.params[name][key] == other.params[name][key]
    for name in ("m2", "m3"):
        a, b = result.params[name][key], other.params[name][key]
        for league in a["leagues"]:
            for weight in ("mu", "home", "rho"):
                assert a["leagues"][league].get(weight) == b["leagues"][league].get(
                    weight
                )
        assert a["leagues"]["39"]["days"] != b["leagues"]["39"]["days"]
    assert all(result.temperatures[n][key] == other.temperatures[n][key] for n in NAMES)
    # Team strengths do use the result within its own block.
    later = [
        m.fixture_id
        for m in data.matches
        if m.split == "validation"
        and m.month == 11
        and m.league == "39"
        and m.cutoff >= changed.known_at
    ]
    assert any(result.predictions["m2"][f] != other.predictions["m2"][f] for f in later)


def test_validation_results_cannot_change_the_hyperparameters(base):
    data, result = base
    scores = {m.fixture_id: (0, 4) for m in data.matches if m.split == "validation"}
    _, other = run(scores=scores)
    assert other.hyperparameters == result.hyperparameters
    assert other.grid == result.grid


def test_calibration_uses_only_earlier_known_predictions(base):
    data, result = base
    first = "comparison-2023-08"
    for name in NAMES:
        assert first in result.temperatures[name]
    changed = _middle(data)
    _, other = run(scores={changed.fixture_id: (9, 0)})
    for month in ("2023-08", "2023-09", "2023-10", "2023-11"):
        key = f"comparison-{month}"
        assert result.temperatures["m0"][key] == other.temperatures["m0"][key]
    assert result.temperatures["m0"] != other.temperatures["m0"]


def test_a_fixture_without_a_result_is_still_predicted():
    stored = inputs()
    fixture = next(
        r.fixture_id
        for r in stored.requests
        if r.season == "2023" and r.kickoff.month == 11
    )
    data, result = run(unplayed=frozenset({fixture}))
    assert fixture in result.predictions["m3"]
    assert next(m for m in data.matches if m.fixture_id == fixture).outcome is None


def test_newcomers_are_flagged_as_new_teams(base):
    data, _ = base
    new = [m for m in data.matches if m.new_team]
    assert new and {m.season for m in new} == {"2023"}
    assert all({m.home, m.away} & {106, 206} for m in new)


def test_without_tuning_months_there_is_nothing_to_evaluate():
    data = world(rounds=10)  # August to October only
    with pytest.raises(ValueError, match="ajuste"):
        evaluate(data, GRIDS)


def test_a_fit_that_fails_is_recorded_and_predicted_with_m0(monkeypatch):
    def failing(*args, **options):
        raise NotConverged("forzado")

    monkeypatch.setattr(EloModel, "fit", failing)
    data, result = run()
    blocks = build_blocks(data)
    recorded = [f for f in result.fallbacks if f["model"] == "m1"]
    assert [(f["block"], f["reason"]) for f in recorded] == [
        (b.key, "forzado") for b in blocks
    ]
    for fixture, found in result.predictions["m1"].items():
        assert "fallback_m0" in found.flags
        assert found.probabilities == result.predictions["m0"][fixture].probabilities
    assert all(row["fallbacks"] == row["n"] for row in result.grid["m1"])
