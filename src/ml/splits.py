"""Walk-forward folds: each validation month is predicted from what preceded it."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class LabelledMatch:
    fixture_id: int
    split: str
    kickoff: datetime
    cutoff: datetime
    known_at: datetime  # when its result, the label, became known


@dataclass(frozen=True)
class Fold:
    month: str
    # Everything known before the block: the train season and earlier validation months.
    train: tuple[int, ...]
    validation: tuple[int, ...]


def walk_forward_folds(matches: Sequence[LabelledMatch]) -> list[Fold]:
    ordered = sorted(matches, key=lambda m: (m.kickoff, m.fixture_id))
    blocks: dict[str, list[LabelledMatch]] = {}
    for match in ordered:
        if match.split == "validation":
            month = match.kickoff.astimezone(UTC).strftime("%Y-%m")
            blocks.setdefault(month, []).append(match)
    folds = []
    for month, block in blocks.items():
        first_cutoff = min(m.cutoff for m in block)
        inside = {m.fixture_id for m in block}
        train = tuple(
            m.fixture_id
            for m in ordered
            if m.known_at <= first_cutoff and m.fixture_id not in inside
        )
        folds.append(Fold(month, train, tuple(m.fixture_id for m in block)))
    return folds
