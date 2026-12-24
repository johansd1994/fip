"""The A04-04 coverage rule. It reads which values are missing, never labels."""

from collections.abc import Mapping, Sequence
from typing import Any

# A project convention, not a statistical guarantee.
SUFFICIENT_COVERAGE = 0.8


def coverage(
    names: Sequence[str], rows: Sequence[Mapping[str, Any]]
) -> dict[str, dict[str, float | None]]:
    """Share of non-null values per split; rows carry their `split`."""
    splits = {
        split: [r for r in rows if r["split"] == split]
        for split in ("train", "validation")
    }
    return {
        name: {
            split: (
                sum(r[name] is not None for r in found) / len(found) if found else None
            )
            for split, found in splits.items()
        }
        for name in names
    }


def is_sufficient(by_split: Mapping[str, float | None]) -> bool:
    return all(
        share is not None and share >= SUFFICIENT_COVERAGE
        for share in by_split.values()
    )


def sufficient_features(
    rows: Sequence[Mapping[str, Any]], names: Sequence[str]
) -> tuple[str, ...]:
    found = coverage(names, rows)
    return tuple(name for name in names if is_sufficient(found[name]))
