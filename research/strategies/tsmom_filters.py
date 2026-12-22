"""Meta-label filters on top of the TSMOM primary signal.

The primary strategy decides direction/exposure; the filter only scales that
exposure down when a pre-registered macro/sentiment condition is present. It
never creates a position on its own.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

from research.engine import History
from research.strategies.tsmom import Tsmom, TsmomParams


@dataclass(frozen=True)
class TsmomFngParams:
    greed_classification: str = "Extreme Greed"
    exposure_multiplier: float = 0.5


class TsmomFngFilter:
    """Scale TSMOM weights down when the latest known F&G regime is extreme greed.

    ``fng_rows`` is sorted by timestamp: (timestamp_ms, value, classification).
    Only rows with ``timestamp <= history.timestamp`` are visible.
    """

    def __init__(
        self,
        symbols: list[str],
        base_params: TsmomParams | None = None,
        fng_rows: list[tuple[int, int, str]] | None = None,
        params: TsmomFngParams | None = None,
    ):
        self.base = Tsmom(symbols, base_params)
        self.params = params or TsmomFngParams()
        self.fng_rows = sorted(fng_rows or [], key=lambda row: row[0])
        self._timestamps = [row[0] for row in self.fng_rows]

    def _regime_at(self, timestamp: int) -> tuple[int, str] | None:
        index = bisect_right(self._timestamps, timestamp) - 1
        if index < 0:
            return None
        _, value, classification = self.fng_rows[index]
        return value, classification

    def __call__(self, history: History) -> dict[str, float]:
        weights = self.base(history)
        if not weights:
            return {}
        regime = self._regime_at(history.timestamp)
        if regime is None:
            return weights
        _, classification = regime
        if classification.strip().lower() != self.params.greed_classification.strip().lower():
            return weights
        return {symbol: weight * self.params.exposure_multiplier for symbol, weight in weights.items()}
