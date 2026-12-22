"""Long-only Bollinger/z-score mean-reversion strategy for the research harness.

Entry: z-score of the close versus its trailing ``window`` mean/std (population
std) falls to ``<= -entry_z``. Exit: z-score returns to ``>= exit_z``, or the
close hits the fixed stop / target versus the entry price, or ``max_hold_bars``
elapse. Signals are computed on the current bar close; the engine fills at the
next bar open. One equal slot per symbol, capped by ``max_weight``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from research.engine import History


@dataclass(frozen=True)
class MeanReversionParams:
    window: int = 48
    entry_z: float = 2.0
    exit_z: float = 0.0
    stop_pct: float | None = 0.02
    target_pct: float | None = 0.02
    max_hold_bars: int = 48
    max_weight: float = 0.5


class MeanReversion:
    def __init__(self, symbols: list[str], params: MeanReversionParams | None = None):
        self.symbols = [symbol.upper() for symbol in symbols]
        self.params = params or MeanReversionParams()
        self.weight = min(1.0 / len(self.symbols), self.params.max_weight) if self.symbols else 0.0
        self.positions: dict[str, dict[str, float | int]] = {}
        self.pending_entry: set[str] = set()
        self.pending_exit: set[str] = set()

    def _settle_pending(self, history: History) -> None:
        available = set(history.symbols())
        for symbol in list(self.pending_exit):
            self.positions.pop(symbol, None)
            self.pending_exit.discard(symbol)
        for symbol in list(self.pending_entry):
            self.pending_entry.discard(symbol)
            if symbol not in available:
                continue
            bars = history.bars(symbol, lookback=1)
            if not bars:
                continue
            self.positions[symbol] = {
                "entry_idx": history.idx,
                "entry_price": bars[-1].open,
            }

    def _zscore(self, history: History, symbol: str) -> float | None:
        window = self.params.window
        if window < 2:
            return None
        bars = history.bars(symbol, lookback=window)
        if len(bars) < window:
            return None
        closes = [bar.close for bar in bars]
        mean = sum(closes) / len(closes)
        variance = sum((value - mean) ** 2 for value in closes) / len(closes)
        if variance <= 0:
            return None
        std = math.sqrt(variance)
        if std <= 0:
            return None
        return (closes[-1] - mean) / std

    def __call__(self, history: History) -> dict[str, float]:
        self._settle_pending(history)
        available = set(history.symbols())
        params = self.params
        weights: dict[str, float] = {}

        for symbol in self.symbols:
            if symbol not in available:
                continue
            z = self._zscore(history, symbol)
            if z is None:
                if symbol in self.positions:
                    weights[symbol] = self.weight
                continue
            position = self.positions.get(symbol)
            if position is not None:
                last_bar = history.bars(symbol, lookback=1)[-1]
                close = last_bar.close
                entry_price = float(position["entry_price"])
                held = history.idx - int(position["entry_idx"])
                stopped = params.stop_pct is not None and close <= entry_price * (1.0 - params.stop_pct)
                targeted = params.target_pct is not None and close >= entry_price * (1.0 + params.target_pct)
                exit_now = (
                    z >= params.exit_z
                    or stopped
                    or targeted
                    or held >= params.max_hold_bars
                )
                if exit_now:
                    self.pending_exit.add(symbol)
                    continue
                weights[symbol] = self.weight
            elif z <= -params.entry_z:
                self.pending_entry.add(symbol)
                weights[symbol] = self.weight
        return weights
