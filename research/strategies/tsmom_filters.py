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


@dataclass(frozen=True)
class TsmomFundingParams:
    threshold: float = 0.0003
    window_ms: int = 86_400_000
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


class TsmomFundingFilter:
    """Scale TSMOM weights per symbol when trailing 24h funding is extreme positive.

    If ``base_params`` is None the instance only exposes ``filter_weights`` for
    composability (used by combined overlay+funding).
    """

    def __init__(
        self,
        symbols: list[str],
        base_params: TsmomParams | None = None,
        funding_by_symbol: dict[str, dict[int, float]] | None = None,
        params: TsmomFundingParams | None = None,
    ):
        self.base = Tsmom(symbols, base_params) if base_params is not None else None
        self.params = params or TsmomFundingParams()
        self.funding_by_symbol = funding_by_symbol or {}
        self._series: dict[str, tuple[list[int], list[float]]] = {}
        for symbol, rates in self.funding_by_symbol.items():
            ordered = sorted((int(ts), float(rate)) for ts, rate in rates.items())
            self._series[symbol.upper()] = (
                [ts for ts, _ in ordered],
                [rate for _, rate in ordered],
            )

    def _mean_funding(self, symbol: str, timestamp: int) -> float | None:
        series = self._series.get(symbol.upper())
        if series is None:
            return None
        timestamps, rates = series
        left = bisect_right(timestamps, timestamp - self.params.window_ms)
        right = bisect_right(timestamps, timestamp)
        if right <= left:
            return None
        window = rates[left:right]
        return sum(window) / len(window)

    def filter_weights(self, weights: dict[str, float], timestamp: int) -> dict[str, float]:
        if not weights:
            return {}
        filtered: dict[str, float] = {}
        for symbol, weight in weights.items():
            mean = self._mean_funding(symbol, timestamp)
            if mean is not None and mean > self.params.threshold:
                filtered[symbol] = weight * self.params.exposure_multiplier
            else:
                filtered[symbol] = weight
        return filtered

    def __call__(self, history: History) -> dict[str, float]:
        if self.base is None:
            raise ValueError("TsmomFundingFilter sin estrategia base: usar filter_weights")
        return self.filter_weights(self.base(history), history.timestamp)
