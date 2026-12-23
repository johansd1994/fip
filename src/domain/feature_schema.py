"""The feature schema and the check every built row has to pass."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


class SchemaViolation(Exception):
    """The message names features, never values."""


@dataclass(frozen=True)
class FeatureSchema:
    version: str
    source_sha256: str  # of the file it was read from
    features: Sequence[Mapping[str, Any]]  # active and excluded
    labels: Sequence[Mapping[str, Any]]

    @property
    def active(self) -> tuple[str, ...]:
        return tuple(f["name"] for f in self.features if f["status"] == "active")

    def validate(self, values: Mapping[str, Any]) -> None:
        names = set(self.active)
        wrong = sorted(names ^ values.keys())
        if wrong:
            raise SchemaViolation(f"missing or unknown features: {', '.join(wrong)}")
        for feature in self.features:
            if feature["status"] == "active":
                _check(feature, values[feature["name"]])


def _check(feature: Mapping[str, Any], value: Any) -> None:
    name = feature["name"]
    if value is None:
        if not feature["nullable"]:
            raise SchemaViolation(f"{name}: null is not allowed")
        return
    allowed = (int,) if feature["dtype"] == "int" else (int, float)
    if type(value) not in allowed or not math.isfinite(value):
        raise SchemaViolation(f"{name}: expected {feature['dtype']}")
    low, high = feature["range"]
    if (low is not None and value < low) or (high is not None and value > high):
        raise SchemaViolation(f"{name}: out of range")
