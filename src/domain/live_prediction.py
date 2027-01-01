"""A live state as the inputs of the in-play model (docs/ml/04-in-play.md, T3b)."""

from src.domain.in_play import InPlayForecast, InPlayParams, forecast
from src.domain.live import LiveContent

_HALF_TIME = 45


def _minute(content: LiveContent) -> int | None:
    """Each half stays on its side of the break, whatever the provider reports."""
    if content.status == "HT":
        return _HALF_TIME
    if content.elapsed is None:
        return None
    if content.status == "1H":
        return min(content.elapsed, _HALF_TIME)
    return max(content.elapsed, _HALF_TIME + 1)


def live_forecast(
    params: InPlayParams,
    content: LiveContent,
    minute_regressed: bool,
    expected: tuple[float, float] | None,  # goals of the pre-match M3
    *,
    cup: bool,
) -> InPlayForecast:
    if cup:
        return InPlayForecast(None, "cup_match")
    if content.status not in ("1H", "HT", "2H"):
        return InPlayForecast(None, "status_not_in_play")
    if minute_regressed:
        return InPlayForecast(None, "minute_regressed")
    return forecast(
        params, expected, _minute(content), content.score, content.red_cards
    )
