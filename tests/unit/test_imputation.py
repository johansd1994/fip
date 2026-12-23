"""Train-only median imputation."""

import copy

import pytest

from src.ml.imputation import MedianImputer

TRAIN = [
    {"split": "train", "a": 1.0, "b": 10},
    {"split": "train", "a": 3.0, "b": None},
    {"split": "train", "a": None, "b": 30},
    {"split": "train", "a": 100.0, "b": 20},
]


def test_fills_with_the_train_median_and_flags_it():
    imputer = MedianImputer.fit(TRAIN, ("a", "b"))
    other = [{"split": "validation", "a": None, "b": 7, "id": 1}]
    before = copy.deepcopy(other)
    assert imputer.transform(other) == [
        {
            "split": "validation",
            "id": 1,
            "a": 3.0,
            "a_missing": 1,
            "b": 7,
            "b_missing": 0,
        }
    ]
    assert other == before
    assert imputer.medians == {"a": 3.0, "b": 20}


def test_fit_refuses_any_other_split():
    with pytest.raises(ValueError, match="train"):
        MedianImputer.fit(TRAIN + [{"split": "validation", "a": 1.0, "b": 1}], ("a",))


def test_a_feature_without_train_values_raises():
    with pytest.raises(ValueError, match="c"):
        MedianImputer.fit([row | {"c": None} for row in TRAIN], ("a", "c"))
