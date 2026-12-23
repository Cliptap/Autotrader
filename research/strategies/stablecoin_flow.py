"""Stablecoin-flow risk-on strategy (P10.1).

Long-only BTC/ETH exposure gated by the 30-day change in aggregate stablecoin
supply (DefiLlama). When ``S[D] > S[D - lookback_days]`` the regime is risk-on
and each symbol gets ``min(vol_target / annualized_vol_30d, max_weight)``;
otherwise the target is cash ({}). Supply timestamps are UTC 00:00 snapshots
and are read at the bar's timestamp (no lookahead: the decision at bar D closes
before execution at D+1 open).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from research.engine import History

MS_PER_DAY = 86_400_000


@dataclass(frozen=True)
class StablecoinFlowParams:
    lookback_days: int = 30
    vol_window: int = 30
    vol_target: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5


class StablecoinFlow:
    def __init__(
        self,
        symbols: list[str],
        supply_by_timestamp: dict[int, float],
        params: StablecoinFlowParams | None = None,
    ):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.supply = supply_by_timestamp
        self.params = params or StablecoinFlowParams()

    def __call__(self, history: History) -> dict[str, float]:
        params = self.params
        now = int(history.timestamp)
        current = self.supply.get(now)
        past = self.supply.get(now - params.lookback_days * MS_PER_DAY)
        if current is None or past is None or past <= 0 or current <= past:
            return {}

        available = set(history.symbols())
        weights: dict[str, float] = {}
        for symbol in self.symbols:
            if symbol not in available:
                continue
            bars = history.bars(symbol)
            if len(bars) < params.vol_window + 1:
                continue
            vol = self._volatility(bars)
            if vol is None or vol <= 0:
                continue
            exposure = min(params.vol_target / vol, params.max_weight)
            if exposure > 0:
                weights[symbol] = exposure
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
