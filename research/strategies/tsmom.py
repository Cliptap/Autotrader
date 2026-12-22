"""Long-only crypto time-series momentum (Donchian ensemble + volatility target).

Rules:
* For each lookback, the asset is "long" when the close breaks above the high
  of the previous ``lookback`` bars (current bar excluded).
* The signal is the fraction of lookbacks that are long (ensemble).
* Position weight = signal * min(vol_target / annualized_vol, max_weight).
* Volatility is the rolling standard deviation of returns over ``vol_window``.

Long-only on purpose: the literature finds the short leg of crypto momentum
loses money; the edge is in the long leg.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from research.engine import History


@dataclass(frozen=True)
class TsmomParams:
    lookbacks: tuple[int, ...] = (20, 40, 80)
    vol_window: int = 30
    vol_target: float = 0.30
    periods_per_year: float = 365.0
    max_weight: float = 0.5
    long_short: bool = False


class Tsmom:
    def __init__(self, symbols: list[str], params: TsmomParams | None = None):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.params = params or TsmomParams()

    def __call__(self, history: History) -> dict[str, float]:
        params = self.params
        min_bars = max(params.lookbacks) + 1
        weights: dict[str, float] = {}
        available = set(history.symbols())
        for symbol in self.symbols:
            if symbol not in available:
                continue
            bars = history.bars(symbol)
            if len(bars) < min_bars:
                continue
            close = bars[-1].close
            votes = 0
            for lookback in params.lookbacks:
                previous = bars[-lookback - 1 : -1]
                high = max(bar.high for bar in previous)
                if close > high:
                    votes += 1
                elif params.long_short and close < min(bar.low for bar in previous):
                    votes -= 1
            if votes == 0:
                continue
            fraction = votes / len(params.lookbacks)
            vol = self._volatility(bars)
            if vol is None or vol <= 0:
                continue
            exposure = min(params.vol_target / vol, params.max_weight)
            weights[symbol] = fraction * exposure
        return weights

    def _volatility(self, bars) -> float | None:
        window = self.params.vol_window
        closes = [bar.close for bar in bars[-(window + 1) :]]
        if len(closes) < 3:
            return None
        returns = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes))]
        mean = sum(returns) / len(returns)
        variance = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
        return math.sqrt(variance) * math.sqrt(self.params.periods_per_year)
