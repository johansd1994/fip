"""Predict in play what was observed and has no prediction yet."""

from dataclasses import dataclass

from src.application.ports import LivePredictionPort, PendingState
from src.domain.in_play import InPlayForecast, InPlayParams
from src.domain.live_prediction import live_forecast


@dataclass(frozen=True)
class PredictLive:
    store: LivePredictionPort
    version_id: str
    params: InPlayParams

    def execute(self) -> int | None:
        """Predictions stored; None while the version is not registered."""
        return self.store.predict(self.version_id, self._calculate)

    def _calculate(self, found: PendingState) -> InPlayForecast:
        return live_forecast(
            self.params,
            found.content,
            found.minute_regressed,
            found.expected,
            cup=found.cup,
        )
