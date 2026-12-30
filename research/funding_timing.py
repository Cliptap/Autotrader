"""Contrarian funding-rate timing strategy for daily crypto spot (P10.13).

Funding is a positioning gauge: persistently positive funding means crowded
longs (and vice versa). For each daily bar D, the strategy averages the daily
funding sums of the last ``window_days`` UTC days (inclusive) and goes long only
when that average is at or below ``threshold`` (default 0). Spot long-only, sized
with a per-asset volatility target; no lookahead because all funding rates of
day D are timestamped before the daily close and signals execute next open.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from research.engine import History


@dataclass(frozen=True)
class FundingTimingParams:
    window_days: int = 3
    vol_window: int = 30
    vol_target: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5
    threshold: float = 0.0


class FundingTiming:
    def __init__(
        self,
        symbols: list[str],
        funding_by_day: dict[str, dict[date, float]],
        params: FundingTimingParams | None = None,
    ):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.funding_by_day = {
            symbol.upper(): dict(days) for symbol, days in funding_by_day.items()
        }
        self.params = params or FundingTimingParams()

    def __call__(self, history: History) -> dict[str, float]:
        params = self.params
        min_bars = params.vol_window + 1
        available = set(history.symbols())
        current_day = datetime.fromtimestamp(history.timestamp / 1000, tz=UTC).date()
        weights: dict[str, float] = {}
        for symbol in self.symbols:
            if symbol not in available:
                continue
            bars = history.bars(symbol)
            if len(bars) < min_bars:
                continue
            days = self.funding_by_day.get(symbol, {})
            values: list[float] = []
            for offset in range(params.window_days):
                value = days.get(current_day - timedelta(days=offset))
                if value is None:
                    break
                values.append(float(value))
            if len(values) != params.window_days:
                continue
            if sum(values) / len(values) > params.threshold:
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
