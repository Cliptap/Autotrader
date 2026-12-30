"""Macro risk-on regime filter for daily long-only crypto (P10.14).

Risk-on definition: SPY closes above its ``spy_window``-day SMA and UUP closes
below its ``uup_window``-day SMA. When risk-on, each crypto symbol gets a
per-asset volatility-target weight; otherwise the strategy holds cash. Macro
values are read from the latest available daily bar with date <= the crypto
bar date (no lookahead).
"""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from research.data import load_klines
from research.engine import History


@dataclass(frozen=True)
class MacroRegimeParams:
    spy_window: int = 200
    uup_window: int = 200
    vol_window: int = 30
    vol_target: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5
    max_total_weight: float = 1.0


def load_trend_by_day(path: str | Path, window: int = 200) -> dict[date, bool]:
    """Return date -> (close > SMA(window)) for a daily bar CSV."""
    bars = load_klines(path)
    if len(bars) < window:
        return {}
    closes = [float(bar.close) for bar in bars]
    out: dict[date, bool] = {}
    for index in range(window - 1, len(bars)):
        sma = sum(closes[index - window + 1 : index + 1]) / window
        day = datetime.fromtimestamp(bars[index].timestamp / 1000, tz=UTC).date()
        out[day] = closes[index] > sma
    return out


class MacroRegimeStrategy:
    def __init__(
        self,
        symbols: list[str],
        spy_trend: dict[date, bool],
        uup_trend: dict[date, bool],
        params: MacroRegimeParams | None = None,
    ):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.params = params or MacroRegimeParams()
        self.spy_trend = dict(spy_trend)
        self.uup_trend = dict(uup_trend)
        self._spy_days = sorted(self.spy_trend)
        self._uup_days = sorted(self.uup_trend)

    @staticmethod
    def _latest(days: list[date], values: dict[date, bool], day: date) -> bool | None:
        index = bisect_right(days, day) - 1
        if index < 0:
            return None
        return values[days[index]]

    def _risk_on(self, history: History) -> bool:
        current_day = datetime.fromtimestamp(history.timestamp / 1000, tz=UTC).date()
        spy_above = self._latest(self._spy_days, self.spy_trend, current_day)
        uup_below = self._latest(self._uup_days, self.uup_trend, current_day)
        return spy_above is True and uup_below is False

    def __call__(self, history: History) -> dict[str, float]:
        params = self.params
        min_bars = params.vol_window + 1
        if not self._risk_on(history):
            return {}
        available = set(history.symbols())
        weights: dict[str, float] = {}
        for symbol in self.symbols:
            if symbol not in available:
                continue
            bars = history.bars(symbol)
            if len(bars) < min_bars:
                continue
            closes = [bar.close for bar in bars[-(params.vol_window + 1) :]]
            returns = [
                closes[i] / closes[i - 1] - 1.0
                for i in range(1, len(closes))
                if closes[i - 1] > 0
            ]
            if len(returns) < 3:
                continue
            mean = sum(returns) / len(returns)
            variance = sum((value - mean) ** 2 for value in returns) / (len(returns) - 1)
            ann_vol = math.sqrt(max(variance, 0.0) * params.periods_per_year)
            if ann_vol <= 0:
                continue
            weight = min(params.vol_target / ann_vol, params.max_weight)
            if weight > 0:
                weights[symbol] = weight
        return weights


class MacroRegimePortfolioStrategy(MacroRegimeStrategy):
    """Risk-on macro filter plus a portfolio-volatility target overlay."""

    def __call__(self, history: History) -> dict[str, float]:
        params = self.params
        min_bars = max(params.vol_window + 1, 3)
        if not self._risk_on(history):
            return {}
        available = set(history.symbols())
        vols: dict[str, float] = {}
        returns: dict[str, list[float]] = {}
        for symbol in self.symbols:
            if symbol not in available:
                continue
            bars = history.bars(symbol)
            if len(bars) < min_bars:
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
        if not vols:
            return {}
        inverse = {symbol: 1.0 / vol for symbol, vol in vols.items()}
        total_inverse = sum(inverse.values())
        if total_inverse <= 0:
            return {}
        raw = {symbol: value / total_inverse for symbol, value in inverse.items()}
        selected = list(raw)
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
                portfolio_variance += (
                    raw[symbol_i] * raw[symbol_j] * covariance[i][j]
                )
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
