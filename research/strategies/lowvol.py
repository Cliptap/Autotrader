"""Cross-sectional low-volatility long-only strategy (P10.18).

Ranks symbols by trailing annualized volatility, selects the ``top_k`` lowest,
weights them inversely to volatility, and scales the basket by covariance-based
portfolio volatility to ``vol_target``. Designed for monthly rebalancing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from research.engine import History


@dataclass(frozen=True)
class LowVolParams:
    vol_window: int = 30
    top_k: int = 4
    vol_target: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5
    max_total_weight: float = 1.0


class LowVol:
    def __init__(self, symbols: list[str], params: LowVolParams | None = None):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.params = params or LowVolParams()

    def __call__(self, history: History) -> dict[str, float]:
        params = self.params
        available = set(history.symbols())
        vols: dict[str, float] = {}
        returns: dict[str, list[float]] = {}
        for symbol in self.symbols:
            if symbol not in available:
                continue
            bars = history.bars(symbol)
            if len(bars) < params.vol_window + 1:
                continue
            closes = [bar.close for bar in bars[-(params.vol_window + 1) :]]
            rets = [
                closes[i] / closes[i - 1] - 1.0
                for i in range(1, len(closes))
                if closes[i - 1] > 0
            ]
            if len(rets) < 3:
                continue
            mean = sum(rets) / len(rets)
            variance = sum((value - mean) ** 2 for value in rets) / (len(rets) - 1)
            ann_vol = math.sqrt(max(variance, 0.0) * params.periods_per_year)
            if ann_vol <= 0:
                continue
            vols[symbol] = ann_vol
            returns[symbol] = rets
        if len(vols) < params.top_k:
            return {}
        ranked = sorted(vols, key=lambda symbol: (vols[symbol], symbol))
        selected = ranked[: params.top_k]
        inverse = {symbol: 1.0 / vols[symbol] for symbol in selected}
        total_inverse = sum(inverse.values())
        if total_inverse <= 0:
            return {}
        raw = {symbol: inverse[symbol] / total_inverse for symbol in selected}
        length = min(len(returns[symbol]) for symbol in selected)
        if length < 2:
            return {}
        columns = [returns[symbol][-length:] for symbol in selected]
        means = [sum(column) / length for column in columns]
        covariance = [
            [
                sum((a - means[i]) * (b - means[j]) for a, b in zip(columns[i], columns[j]))
                / (length - 1)
                for j in range(len(selected))
            ]
            for i in range(len(selected))
        ]
        portfolio_variance = 0.0
        for i, symbol_i in enumerate(selected):
            for j, symbol_j in enumerate(selected):
                portfolio_variance += raw[symbol_i] * raw[symbol_j] * covariance[i][j]
        if portfolio_variance <= 0:
            return {}
        portfolio_vol = math.sqrt(portfolio_variance * params.periods_per_year)
        if portfolio_vol <= 0:
            return {}
        exposure = min(params.vol_target / portfolio_vol, params.max_total_weight)
        weights: dict[str, float] = {}
        for symbol in selected:
            weight = min(raw[symbol] * exposure, params.max_weight)
            if weight > 0:
                weights[symbol] = weight
        total = sum(weights.values())
        if total > params.max_total_weight and total > 0:
            scale = params.max_total_weight / total
            weights = {symbol: weight * scale for symbol, weight in weights.items()}
        return weights
