"""Frozen hyperparameters over 2024/25. All data is synthetic."""

from dataclasses import replace

import pytest

from src.analytics.cohort import Opening
from src.ml.evaluation import walk
from src.ml.evaluation.walk import (
    build_blocks,
    default_models,
    evaluate,
    walk_frozen,
)
from tests.synthetic_models import inputs, world
from tests.unit.test_walk import GRIDS

OPENING = Opening("2024")
SEASONS = (2022, 2023, 2024)
LEAGUE = {"leagues": ("39",)}


@pytest.fixture(scope="module")
def frozen():
    return world(**LEAGUE)


@pytest.fixture(scope="module")
def full():
    return world(**LEAGUE, seasons=SEASONS, opening=OPENING)


@pytest.fixture(scope="module")
def original(frozen):
    return evaluate(frozen, GRIDS)


@pytest.fixture(scope="module")
def final(frozen, full, original):
    return walk_frozen(frozen, full, default_models, original.hyperparameters)


def test_the_open_seasons_of_the_full_world_are_the_frozen_ones(frozen, full):
    assert full.matches[: len(frozen.matches)] == frozen.matches


def test_monthly_test_blocks_are_added_after_the_others(frozen, full, final):
    blocks = final[1]
    before = build_blocks(frozen)
    assert blocks[: len(before)] == before
    added = blocks[len(before) :]
    assert added[0].key == "test-2024-08" and {b.kind for b in added} == {"test"}
    assert {m.season for b in added for m in b.targets} == {"2024"}
    assert not any(b.kind == "test" for b in before)


def test_nothing_is_tuned_and_the_open_blocks_do_not_move(
    frozen, full, original, monkeypatch
):
    def never(*arguments):
        raise AssertionError("no grid search on the final path")

    monkeypatch.setattr(walk, "_select", never)
    hyper = original.hyperparameters
    result, blocks = walk_frozen(frozen, full, default_models, hyper)
    assert result.hyperparameters == hyper and not result.grid
    for name in hyper:
        for fixture, found in original.predictions[name].items():
            assert result.predictions[name][fixture] == found
        for block, params in original.params[name].items():
            assert result.params[name][block] == params
        assert original.temperatures[name].items() <= (
            result.temperatures[name].items()
        )
        assert set(result.predictions[name]) == {
            m.fixture_id for b in blocks for m in b.targets
        }


def test_a_test_block_is_refitted_and_calibrated_with_what_was_known(full, final):
    result, blocks = final
    first, second = [b for b in blocks if b.kind == "test"][:2]
    # M0 counts what was known at the first cutoff, earlier 2024/25 included.
    assert result.params["m0"][first.key] != result.params["m0"][second.key]
    for block in (first, second):
        assert result.temperatures["m1"][block.key] > 0
        assert block.targets[0].fixture_id in result.calibrated["m1"]


def test_every_test_block_is_fitted_with_the_given_hyperparameters(
    full, original, final
):
    result, blocks = final
    models = default_models(full)
    for block in (b for b in blocks if b.kind == "test"):
        for name, hyper in original.hyperparameters.items():
            expected = models[name].fit(full.matches, block.targets, hyper)
            assert result.params[name][block.key] == expected, (name, block.key)


def test_later_results_cannot_change_earlier_predictions(frozen, original, final):
    result, blocks = final
    last = blocks[-1]
    ids = {m.fixture_id for m in last.targets}
    changed = world(
        **LEAGUE,
        seasons=SEASONS,
        opening=OPENING,
        scores={fixture: (9, 0) for fixture in ids},
    )
    assert any(m.goals_home == 9 for m in changed.matches)
    again = walk_frozen(frozen, changed, default_models, original.hyperparameters)[0]
    for name in original.hyperparameters:
        for block in blocks:
            for match in block.targets:
                fixture = match.fixture_id
                assert again.predictions[name][fixture] == (
                    result.predictions[name][fixture]
                )
                assert again.calibrated[name].get(fixture) == (
                    result.calibrated[name].get(fixture)
                )


def test_the_open_part_alone_is_the_original_walk(frozen, original):
    result, blocks = walk_frozen(frozen, None, default_models, original.hyperparameters)
    assert blocks == build_blocks(frozen)
    assert result.predictions == original.predictions
    assert result.calibrated == original.calibrated
    assert replace(result, grid={}).params == original.params


def test_stored_inputs_of_three_seasons_keep_the_two_season_part():
    leagues = {"leagues": ("39", "140")}
    two = inputs(**leagues)
    three = inputs(**leagues, seasons=SEASONS)
    kept = [r for r in three.revisions if r.season != "2024"]
    # Fixture ids shift after the first league; everything else is the same.
    assert [(r.home, r.away, r.goals_home, r.goals_away) for r in kept] == [
        (r.home, r.away, r.goals_home, r.goals_away) for r in two.revisions
    ]
