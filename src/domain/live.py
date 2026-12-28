"""The state of a match in play and how two observations of it compare.

None means unknown and is never turned into zero.
"""

from dataclasses import dataclass

from src.domain.fixtures import Score


@dataclass(frozen=True)
class LiveContent:
    """Everything a sighting says but its time: what makes two states differ."""

    status: str  # the provider's code; it names the period
    elapsed: int | None
    extra: int | None  # added time
    score: Score
    red_cards: tuple[int, int] | None  # home, away


def minute_regressed(previous: LiveContent, current: LiveContent) -> bool:
    """The clock went back without the period changing."""
    if (
        previous.status != current.status
        or previous.elapsed is None
        or current.elapsed is None
    ):
        return False
    if current.elapsed != previous.elapsed:
        return current.elapsed < previous.elapsed
    if previous.extra is None or current.extra is None:
        return False
    return current.extra < previous.extra


def score_corrected(previous: LiveContent, current: LiveContent) -> bool:
    """A goal was taken back."""
    return any(
        before is not None and after is not None and after < before
        for before, after in (
            (previous.score.home, current.score.home),
            (previous.score.away, current.score.away),
        )
    )
