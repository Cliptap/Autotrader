"""Cross-sectional short-term reversal for the research harness (P10.17).

Long the worst ``top_k`` performers over ``lookback`` bars and short the best
``top_k`` performers. Weights are dollar-neutral at 50% gross long / 50% gross
short, then scaled by covariance-based portfolio volatility to ``vol_target``.
Designed for monthly rebalancing (Config(rebalance_every="month",
allow_short=True)).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from research.engine import History


@dataclass(frozen=True)
class ReversalParams:
    lookback: int = 21
    top_k: int = 3
    vol_window: int = 30
    vol_target: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5
    max_total_weight: float = 1.0


class Reversal:
    def __init__(self, symbols: list[str], params: ReversalParams | None = None):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.params = params or ReversalParams()

    def __call__(self, history: History) -> dict[str, float]:
        params = self.params
        min_bars = max(params.lookback, params.vol_window) + 1
        available = set(history.symbols())
        scores: dict[str, float] = {}
        returns: dict[str, list[float]] = {}
        for symbol in self.symbols:
            if symbol not in available:
                continue
            bars = history.bars(symbol)
            if len(bars) < min_bars:
                continue
            close = bars[-1].close
            previous = bars[-1 - params.lookback].close
            if close <= 0 or previous <= 0:
                continue
            scores[symbol] = close / previous - 1.0
            closes = [bar.close for bar in bars[-(params.vol_window + 1) :]]
            rets = [
                closes[i] / closes[i - 1] - 1.0
                for i in range(1, len(closes))
                if closes[i - 1] > 0
            ]
            if len(rets) < 3:
                scores.pop(symbol, None)
                continue
            returns[symbol] = rets
        if len(scores) < 2 * params.top_k:
            return {}
        ranked = sorted(scores, key=lambda symbol: (scores[symbol], symbol))
        longs = ranked[: params.top_k]
        shorts = ranked[-params.top_k :]
        if set(longs) & set(shorts):
            return {}
        raw: dict[str, float] = {}
        for symbol in longs:
            raw[symbol] = 0.5 / params.top_k
        for symbol in shorts:
            raw[symbol] = -0.5 / params.top_k

        selected = longs + shorts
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
            weight = max(-params.max_weight, min(params.max_weight, raw[symbol] * exposure))
            if weight != 0:
                weights[symbol] = weight
        gross = sum(abs(weight) for weight in weights.values())
        if gross > params.max_total_weight and gross > 0:
            scale = params.max_total_weight / gross
            weights = {symbol: weight * scale for symbol, weight in weights.items()}
        return weights
