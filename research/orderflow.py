"""Taker buy/sell imbalance strategy for daily crypto bars (P10.12).

The input is Binance's ``taker_buy_base`` / ``volume`` fields. For each bar:

    imbalance_t = (2 * taker_buy_base_t - volume_t) / volume_t

Positive values mean aggressive buyers dominated that bar; negative values mean
aggressive sellers dominated. The strategy averages the last ``flow_window``
bars and goes long symbols whose average is above ``threshold``, sized with a
per-asset volatility target. Signals are computed only from the history view
(no lookahead); the engine executes them at the next bar's open.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path

from research.engine import History


@dataclass(frozen=True)
class TakerFlowParams:
    flow_window: int = 5
    vol_window: int = 30
    vol_target: float = 0.10
    periods_per_year: float = 365.0
    max_weight: float = 0.5
    threshold: float = 0.0


def load_taker_imbalance(path: str | Path) -> dict[int, float]:
    """Read a Binance kline CSV and return timestamp -> taker imbalance."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"no existe {source}")
    out: dict[int, float] = {}
    with source.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"timestamp", "volume", "taker_buy_base"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"faltan columnas en {source}: {', '.join(sorted(missing))}")
        for row in reader:
            try:
                timestamp = int(row["timestamp"])
                volume = float(row["volume"])
                taker_buy = float(row["taker_buy_base"])
            except (KeyError, TypeError, ValueError):
                continue
            if volume <= 0:
                continue
            out[timestamp] = (2.0 * taker_buy - volume) / volume
    return out


class TakerFlowTrend:
    def __init__(
        self,
        symbols: list[str],
        imbalance_by_symbol: dict[str, dict[int, float]],
        params: TakerFlowParams | None = None,
    ):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.imbalance = imbalance_by_symbol
        self.params = params or TakerFlowParams()

    def __call__(self, history: History) -> dict[str, float]:
        params = self.params
        min_bars = max(params.flow_window, params.vol_window) + 1
        available = set(history.symbols())
        weights: dict[str, float] = {}
        for symbol in self.symbols:
            if symbol not in available:
                continue
            bars = history.bars(symbol)
            if len(bars) < min_bars:
                continue
            flows_map = self.imbalance.get(symbol, {})
            flows = [flows_map.get(bar.timestamp) for bar in bars[-params.flow_window :]]
            if any(value is None for value in flows):
                continue
            average = sum(float(value) for value in flows) / len(flows)
            if average <= params.threshold:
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
