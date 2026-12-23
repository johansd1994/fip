"""Median imputation fitted once on the train season and reused in every fold.

The months of validation that a later fold trains on do not refit the medians, so
rows are never relabelled to pass the check in fit. The stored dataset keeps nulls.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import median
from typing import Any


@dataclass(frozen=True)
class MedianImputer:
    medians: Mapping[str, float]

    @classmethod
    def fit(
        cls, rows: Sequence[Mapping[str, Any]], features: Sequence[str]
    ) -> "MedianImputer":
        if any(row.get("split") != "train" for row in rows):
            raise ValueError("the imputer is fitted on train rows only")
        medians = {}
        for name in features:
            known = [row[name] for row in rows if row[name] is not None]
            if not known:
                raise ValueError(f"no train values for {name}")
            medians[name] = median(known)
        return cls(medians)

    def transform(self, rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        filled = []
        for row in rows:
            new = dict(row)
            for name, fallback in self.medians.items():
                missing = new[name] is None
                new[f"{name}_missing"] = int(missing)
                if missing:
                    new[name] = fallback
            filled.append(new)
        return filled
