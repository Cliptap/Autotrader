"""TSMOM with a portfolio-volatility risk overlay (long-only).

Signal: same Donchian ensemble and per-asset annualised vol as ``Tsmom``.
Overlay: among symbols with a positive signal, allocate by ``signal / vol``
(normalised to 1), estimate the basket's annualised volatility from the last
``vol_window`` daily returns and scale total exposure to ``target_vol`` with
caps. This replaces the independent per-asset vol target with a portfolio risk
target; it does not select a different asset universe.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from research.engine import History


@dataclass(frozen=True)
class TsmomOverlayParams:
    lookbacks: tuple[int, ...] = (20, 40, 80)
    vol_window: int = 30
    target_vol: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5
    max_total_weight: float = 1.0


class TsmomPortfolioOverlay:
    def __init__(self, symbols: list[str], params: TsmomOverlayParams | None = None):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.params = params or TsmomOverlayParams()

    def __call__(self, history: History) -> dict[str, float]:
        params = self.params
        min_bars = max(max(params.lookbacks), params.vol_window) + 1
        available = set(history.symbols())
        signals: dict[str, float] = {}
        vols: dict[str, float] = {}
        returns: dict[str, list[float]] = {}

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
                if close > max(bar.high for bar in previous):
                    votes += 1
            if votes == 0:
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
            signals[symbol] = votes / len(params.lookbacks)
            vols[symbol] = ann_vol
            returns[symbol] = rets

        if not signals:
            return {}

        raw = {symbol: signals[symbol] / vols[symbol] for symbol in signals}
        total_raw = sum(raw.values())
        if total_raw <= 0:
            return {}
        raw = {symbol: weight / total_raw for symbol, weight in raw.items()}

        selected = list(signals)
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
        exposure = min(params.target_vol / portfolio_vol, params.max_total_weight)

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
