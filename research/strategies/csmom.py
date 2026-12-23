"""Cross-sectional momentum for the research harness.

Long-only (default) at each bar:
* score every symbol by its average simple return over ``lookbacks``;
* keep only symbols with a positive absolute score;
* take the top ``top_k``;
* weight them inversely to their annualised volatility, then scale the basket
  so its estimated annualised portfolio volatility targets ``vol_target``
  (capped at ``max_total_weight``).

``long_short=True`` runs a dollar-neutral version: long the top ``top_k`` and
short the bottom ``top_k`` by score, equal weight within each leg (+50% gross
long / -50% gross short), scaled by the signed covariance-based portfolio
volatility to ``vol_target`` (capped at ``max_total_weight``). It requires the
engine to have ``allow_short=True``.

All inputs come from the history view up to the current bar; targets execute at
the next bar open in the engine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from research.engine import History


@dataclass(frozen=True)
class CsmomParams:
    lookbacks: tuple[int, ...] = (20, 40, 80)
    top_k: int = 2
    vol_window: int = 30
    vol_target: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5
    max_total_weight: float = 1.0
    long_short: bool = False


class Csmom:
    def __init__(self, symbols: list[str], params: CsmomParams | None = None):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.params = params or CsmomParams()

    def __call__(self, history: History) -> dict[str, float]:
        if self.params.long_short:
            return self._long_short(history)
        params = self.params
        min_bars = max(max(params.lookbacks), params.vol_window) + 1
        available = set(history.symbols())
        scores: dict[str, float] = {}
        vols: dict[str, float] = {}
        returns: dict[str, list[float]] = {}

        for symbol in self.symbols:
            if symbol not in available:
                continue
            bars = history.bars(symbol)
            if len(bars) < min_bars:
                continue
            close = bars[-1].close
            if close <= 0:
                continue
            mom: list[float] = []
            for lookback in params.lookbacks:
                prev = bars[-1 - lookback].close
                if prev <= 0:
                    break
                mom.append(close / prev - 1.0)
            if len(mom) != len(params.lookbacks):
                continue
            score = sum(mom) / len(mom)
            if score <= 0:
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
            scores[symbol] = score
            vols[symbol] = ann_vol
            returns[symbol] = rets

        if not scores:
            return {}

        ranked = sorted(scores, key=lambda symbol: (-scores[symbol], symbol))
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

    def _long_short(self, history: History) -> dict[str, float]:
        """Dollar-neutral cross-sectional momentum: long top_k / short bottom_k.

        Raw weights give +50% gross to the long leg (equal weight) and -50% gross
        to the short leg (equal weight). The signed portfolio volatility is
        estimated from the 30d covariance matrix and gross is scaled to
        ``vol_target`` (capped at ``max_total_weight``)."""
        params = self.params
        min_bars = max(max(params.lookbacks), params.vol_window) + 1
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
            if close <= 0:
                continue
            mom: list[float] = []
            for lookback in params.lookbacks:
                prev = bars[-1 - lookback].close
                if prev <= 0:
                    break
                mom.append(close / prev - 1.0)
            if len(mom) != len(params.lookbacks):
                continue
            score = sum(mom) / len(mom)

            closes = [bar.close for bar in bars[-(params.vol_window + 1) :]]
            rets = [
                closes[i] / closes[i - 1] - 1.0
                for i in range(1, len(closes))
                if closes[i - 1] > 0
            ]
            if len(rets) < 3:
                continue
            scores[symbol] = score
            returns[symbol] = rets

        if len(scores) < 2 * params.top_k:
            return {}

        ranked = sorted(scores, key=lambda symbol: (-scores[symbol], symbol))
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
            weight = raw[symbol] * exposure
            weight = max(-params.max_weight, min(params.max_weight, weight))
            if weight != 0:
                weights[symbol] = weight
        gross = sum(abs(weight) for weight in weights.values())
        if gross > params.max_total_weight and gross > 0:
            scale = params.max_total_weight / gross
            weights = {symbol: weight * scale for symbol, weight in weights.items()}
        return weights
