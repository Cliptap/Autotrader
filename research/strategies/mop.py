"""Time-series momentum by sign of past returns (MOP-style), monthly rebalance.

For each lookback (e.g. 63/126/252 days = 3/6/12 months) take the sign of the
return over that window; the ensemble signal is the average of those signs in
[-1, +1]. Position weight = signal * min(vol_target / annualized_vol, max_weight).
Positive signals are long, negative signals are short (requires allow_short in
the engine configuration).

Designed to be combined with ``Config(rebalance_every="month", allow_short=True)``:
the signal is evaluated once a month at the last bar of the month, not daily.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from research.engine import History


@dataclass(frozen=True)
class MopParams:
    lookbacks: tuple[int, ...] = (63, 126, 252)
    vol_window: int = 30
    vol_target: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5


class Mop:
    def __init__(self, symbols: list[str], params: MopParams | None = None):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.params = params or MopParams()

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
            votes = 0.0
            for lookback in params.lookbacks:
                past = bars[-lookback - 1].close
                if past <= 0:
                    continue
                ret = close / past - 1.0
                if ret > 0:
                    votes += 1.0
                elif ret < 0:
                    votes -= 1.0
            fraction = votes / len(params.lookbacks)
            if fraction == 0:
                continue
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
