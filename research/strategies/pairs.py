"""BTC/ETH log-spread pairs mean reversion (P10.21).

Stateful monthly/daily signal: enters when the 30-day z-score of log(BTC/ETH)
exceeds +/-2, exits at |z|<=0.5, stops out at |z|>=3.5. Position weights are
dollar-neutral long/short with per-leg weight from spread volatility targeting.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from research.engine import History


@dataclass(frozen=True)
class PairsParams:
    symbol_a: str = "BTCUSDT"
    symbol_b: str = "ETHUSDT"
    window: int = 30
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float = 3.5
    vol_window: int = 30
    target_vol: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5


class PairsReversion:
    def __init__(self, params: PairsParams | None = None):
        self.params = params or PairsParams()
        self.direction = 0

    def __call__(self, history: History) -> dict[str, float]:
        p = self.params
        if p.symbol_a not in history.symbols() or p.symbol_b not in history.symbols():
            return {}
        bars_a = history.bars(p.symbol_a)
        bars_b = history.bars(p.symbol_b)
        need_spread = max(p.window, p.vol_window) + 1
        if len(bars_a) < need_spread or len(bars_b) < need_spread:
            return {}
        spreads = [
            math.log(bar_a.close / bar_b.close)
            for bar_a, bar_b in zip(bars_a, bars_b)
            if bar_a.close > 0 and bar_b.close > 0
        ]
        if len(spreads) < max(p.window, p.vol_window) + 1:
            return {}
        window = spreads[-p.window :]
        mean = sum(window) / len(window)
        variance = sum((value - mean) ** 2 for value in window) / (len(window) - 1)
        std = math.sqrt(max(variance, 0.0))
        if std <= 0:
            self.direction = 0
            return {}
        z = (spreads[-1] - mean) / std

        if abs(z) >= p.stop_z:
            self.direction = 0
        elif self.direction == 0:
            if z >= p.entry_z:
                self.direction = -1  # short BTC / long ETH
            elif z <= -p.entry_z:
                self.direction = 1  # long BTC / short ETH
        elif abs(z) <= p.exit_z:
            self.direction = 0
        if self.direction == 0:
            return {}

        changes = [spreads[i] - spreads[i - 1] for i in range(1, len(spreads))]
        recent = changes[-p.vol_window :]
        change_mean = sum(recent) / len(recent)
        change_var = sum((value - change_mean) ** 2 for value in recent) / (len(recent) - 1)
        spread_vol = math.sqrt(max(change_var, 0.0) * p.periods_per_year)
        if spread_vol <= 0:
            return {}
        weight = min(p.target_vol / spread_vol, p.max_weight)
        if weight <= 0:
            return {}
        if self.direction > 0:
            return {p.symbol_a: weight, p.symbol_b: -weight}
        return {p.symbol_a: -weight, p.symbol_b: weight}
