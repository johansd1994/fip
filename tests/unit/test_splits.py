"""Walk-forward folds by calendar month."""

from datetime import UTC, datetime, timedelta, timezone

from src.ml.splits import LabelledMatch, walk_forward_folds


def when(month, day):
    return datetime(2023, month, day, 14, 0, tzinfo=UTC)


def labelled(fixture, split, kickoff, known_at=None):
    return LabelledMatch(
        fixture,
        split,
        kickoff,
        kickoff - timedelta(hours=1),
        known_at or kickoff + timedelta(hours=24),
    )


MATCHES = [
    labelled(1, "train", when(5, 1)),
    labelled(2, "validation", when(8, 5)),
    labelled(3, "validation", when(8, 31)),
    labelled(4, "validation", when(9, 1)),
    labelled(5, "validation", when(9, 20)),
    labelled(6, "train", when(5, 2), known_at=when(12, 1)),  # corrected late
    labelled(7, "validation", when(10, 2)),
]


def test_one_block_per_month_and_each_validation_match_once():
    folds = walk_forward_folds(MATCHES)
    assert [f.month for f in folds] == ["2023-08", "2023-09", "2023-10"]
    assert [f.validation for f in folds] == [(2, 3), (4, 5), (7,)]


def test_training_is_what_was_known_at_the_first_cutoff_of_the_block():
    folds = walk_forward_folds(MATCHES)
    assert [f.train for f in folds] == [(1,), (1, 2), (1, 2, 3, 4, 5)]
    for fold in folds:
        assert not set(fold.train) & set(fold.validation)


def test_the_known_at_boundary_is_inclusive():
    cutoff = when(8, 5) - timedelta(hours=1)
    folds = walk_forward_folds(
        [
            labelled(1, "train", when(5, 1), known_at=cutoff),
            labelled(2, "train", when(5, 2), known_at=cutoff + timedelta(seconds=1)),
            labelled(3, "validation", when(8, 5)),
        ]
    )
    assert folds[0].train == (1,)


def test_months_are_utc():
    local = timezone(timedelta(hours=-5))
    kickoff = datetime(2023, 8, 31, 22, 0, tzinfo=local)
    [fold] = walk_forward_folds([labelled(1, "validation", kickoff)])
    assert fold.month == "2023-09"


def test_order_of_the_input_does_not_matter():
    assert walk_forward_folds(MATCHES[::-1]) == walk_forward_folds(MATCHES)


def test_blocks_of_chosen_months_of_another_split():
    matches = [
        labelled(1, "train", when(1, 5)),
        labelled(2, "train", when(2, 5)),
        labelled(3, "train", when(3, 5)),
        labelled(4, "validation", when(2, 6)),
    ]
    folds = walk_forward_folds(matches, split="train", months=("2023-02", "2023-03"))
    assert [(f.month, f.validation) for f in folds] == [
        ("2023-02", (2,)),
        ("2023-03", (3,)),
    ]
    assert [f.train for f in folds] == [(1,), (1, 2, 4)]
