"""Event-driven bar backtest with explicit next-bar execution.

Rules that make the evaluation honest:

* A strategy only sees a ``History`` view that ends at the current closed bar.
* Target weights computed at the close of bar ``t`` are executed at the open of
  bar ``t + 1`` (never at the close that produced the signal).
* Fees and slippage are charged on every trade.
* Long-only by default; ``Config(allow_short=True)`` permits short positions
  (weights and units may be negative). No leverage: absolute weights are clamped
  and scaled to ``max_total_weight``.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Protocol


@dataclass(frozen=True)
class Bar:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    available_at: int = 0


class History(Protocol):
    """Read-only view of the bars available at the current decision point."""

    idx: int
    timestamp: int

    def symbols(self) -> list[str]: ...
    def closes(self, symbol: str, lookback: int | None = None) -> list[float]: ...
    def bars(self, symbol: str, lookback: int | None = None) -> list[Bar]: ...


class HistoryView:
    """Bars up to and including ``idx``; nothing after it is reachable."""

    def __init__(self, aligned: dict[str, list[Bar]], idx: int):
        self._aligned = aligned
        self.idx = idx
        self.timestamp = aligned[next(iter(aligned))][idx].timestamp

    def symbols(self) -> list[str]:
        return list(self._aligned)

    def bars(self, symbol: str, lookback: int | None = None) -> list[Bar]:
        series = self._aligned[symbol]
        start = 0 if lookback is None else max(0, self.idx + 1 - lookback)
        return series[start : self.idx + 1]

    def closes(self, symbol: str, lookback: int | None = None) -> list[float]:
        return [bar.close for bar in self.bars(symbol, lookback)]


Strategy = Callable[[History], dict[str, float]]


@dataclass
class Config:
    initial_cash: float = 10_000.0
    fee_rate: float = 0.001
    slippage: float = 0.0005
    max_weight: float = 1.0
    max_total_weight: float = 1.0
    rebalance_threshold: float = 0.001
    allow_short: bool = False
    # "bar": recompute and rebalance every bar (classic daily TSMOM).
    # "month": decide at the close of the last bar of each UTC month and execute
    # at the next bar's open; no rebalances in between.
    rebalance_every: str = "bar"
    fee_rates: dict[str, float] = field(default_factory=dict)
    # symbol -> {timestamp_ms: rate}. Negative rates are a credit.
    funding: dict[str, dict[int, float]] = field(default_factory=dict)

    def fee_for(self, symbol: str) -> float:
        return self.fee_rates.get(symbol, self.fee_rate)


@dataclass
class Trade:
    timestamp: int
    symbol: str
    side: str
    qty: float
    price: float
    value: float
    fee: float


@dataclass
class Result:
    timeline: list[int]
    equity: list[float]
    trades: list[Trade]
    weights: list[dict[str, float]]
    positions: list[dict[str, float]]
    config: Config


def align_bars(series: dict[str, list[Bar]]) -> tuple[list[int], dict[str, list[Bar]]]:
    """Keep only timestamps present in every symbol, sorted ascending."""
    if not series:
        raise ValueError("series vacía")
    by_ts: dict[str, dict[int, Bar]] = {}
    common: set[int] | None = None
    for symbol, bars in series.items():
        mapping = {bar.timestamp: bar for bar in bars}
        if not mapping:
            raise ValueError(f"{symbol} no tiene barras")
        by_ts[symbol] = mapping
        keys = set(mapping)
        common = keys if common is None else common & keys
    timeline = sorted(common or set())
    aligned = {
        symbol: [mapping[ts] for ts in timeline]
        for symbol, mapping in by_ts.items()
    }
    return timeline, aligned


def normalize_target(target: dict[str, float], symbols: list[str], config: Config) -> dict[str, float]:
    weights: dict[str, float] = {}
    for symbol in symbols:
        weight = float(target.get(symbol, 0.0))
        if config.allow_short:
            weight = max(-config.max_weight, min(config.max_weight, weight))
        else:
            weight = max(0.0, min(config.max_weight, weight))
        if weight != 0:
            weights[symbol] = weight
    total = sum(abs(weight) for weight in weights.values())
    if total > config.max_total_weight and total > 0:
        scale = config.max_total_weight / total
        weights = {symbol: weight * scale for symbol, weight in weights.items()}
    return weights


def _rebalance(
    cash: float,
    units: dict[str, float],
    opens: dict[str, float],
    target: dict[str, float],
    config: Config,
    timestamp: int,
) -> tuple[float, list[Trade]]:
    equity = cash + sum(units[symbol] * opens[symbol] for symbol in units)
    if equity <= 0:
        return cash, []
    trades: list[Trade] = []
    threshold = config.rebalance_threshold * equity

    # Sells first so the cash is available for the buys. With allow_short, a
    # "sell" can also open/extend a short (units goes negative); the target
    # clamp guarantees long-only never oversells its held units.
    for symbol in units:
        desired = target.get(symbol, 0.0) * equity
        current = units[symbol] * opens[symbol]
        delta = desired - current
        if delta < -threshold:
            price = opens[symbol] * (1 - config.slippage)
            qty = (-delta) / opens[symbol]
            value = qty * price
            fee = value * config.fee_for(symbol)
            cash += value - fee
            units[symbol] -= qty
            trades.append(Trade(timestamp, symbol, "sell", qty, price, value, fee))

    for symbol in units:
        desired = target.get(symbol, 0.0) * equity
        current = units[symbol] * opens[symbol]
        delta = desired - current
        if delta > threshold:
            price = opens[symbol] * (1 + config.slippage)
            qty = delta / price
            cost = qty * price
            fee = cost * config.fee_for(symbol)
            if cost + fee > cash:
                scale = cash / (cost + fee) if cost + fee > 0 else 0.0
                qty *= scale
                cost *= scale
                fee *= scale
            if qty <= 0:
                continue
            cash -= cost + fee
            units[symbol] += qty
            trades.append(Trade(timestamp, symbol, "buy", qty, price, cost, fee))

    return cash, trades


def _decision_due(idx: int, timeline: list[int], rebalance_every: str) -> bool:
    """Whether the strategy should be evaluated after bar ``idx`` closes."""
    if rebalance_every == "bar":
        return True
    if rebalance_every != "month":
        raise ValueError(f"rebalance_every inválido: {rebalance_every}")
    # Month-end decision: the next bar belongs to a different UTC month, so its
    # open executes the target (never at the close that produced the signal).
    if idx >= len(timeline) - 1:
        return False
    current = datetime.fromtimestamp(timeline[idx] / 1000, tz=timezone.utc)
    following = datetime.fromtimestamp(timeline[idx + 1] / 1000, tz=timezone.utc)
    return (current.year, current.month) != (following.year, following.month)


def run_backtest(series: dict[str, list[Bar]], strategy: Strategy, config: Config | None = None) -> Result:
    config = config or Config()
    timeline, aligned = align_bars(series)
    if len(timeline) < 2:
        raise ValueError("se necesitan al menos 2 barras alineadas")
    if config.rebalance_every not in ("bar", "month"):
        raise ValueError(f"rebalance_every inválido: {config.rebalance_every}")

    symbols = list(aligned)
    cash = config.initial_cash
    units = {symbol: 0.0 for symbol in symbols}
    pending: dict[str, float] | None = None
    equity_curve: list[float] = []
    trades: list[Trade] = []
    weights_log: list[dict[str, float]] = []
    positions_log: list[dict[str, float]] = []
    monthly = config.rebalance_every == "month"

    for idx, ts in enumerate(timeline):
        today = {symbol: aligned[symbol][idx] for symbol in symbols}
        opens = {symbol: today[symbol].open for symbol in symbols}

        if pending is not None:
            cash, day_trades = _rebalance(cash, units, opens, pending, config, ts)
            trades.extend(day_trades)
            weights_log.append(dict(pending))
            if monthly:
                pending = None
        else:
            weights_log.append({})

        # Funding is charged on open positions at the funding timestamp.
        for symbol in symbols:
            rate = config.funding.get(symbol, {}).get(ts)
            if rate and units[symbol] > 0:
                cash -= units[symbol] * today[symbol].close * rate

        equity = cash + sum(units[symbol] * today[symbol].close for symbol in symbols)
        equity_curve.append(equity)
        positions_log.append({symbol: units[symbol] * today[symbol].close for symbol in symbols})

        if _decision_due(idx, timeline, config.rebalance_every):
            history = HistoryView(aligned, idx)
            target = strategy(history) or {}
            pending = normalize_target(target, symbols, config)

    return Result(
        timeline=timeline,
        equity=equity_curve,
        trades=trades,
        weights=weights_log,
        positions=positions_log,
        config=config,
    )


def buy_and_hold(symbol: str = "BTCUSDT", weight: float = 1.0) -> Strategy:
    def strategy(history: History) -> dict[str, float]:
        return {symbol: weight}

    return strategy


def scramble_after(series: dict[str, list[Bar]], cut_timestamp: int, seed: int = 7) -> dict[str, list[Bar]]:
    """Return a copy where every bar after ``cut_timestamp`` is replaced by noise.

    Used to prove that a strategy's decisions up to the cut do not depend on
    future data.
    """
    rng = random.Random(seed)
    scrambled: dict[str, list[Bar]] = {}
    for symbol, bars in series.items():
        out: list[Bar] = []
        last_close = None
        for bar in bars:
            if bar.timestamp <= cut_timestamp:
                out.append(bar)
                last_close = bar.close
                continue
            base = last_close if last_close is not None else bar.close
            noisy = base * (1 + rng.uniform(-0.2, 0.2))
            last_close = noisy
            out.append(
                Bar(
                    timestamp=bar.timestamp,
                    open=noisy,
                    high=noisy * 1.01,
                    low=noisy * 0.99,
                    close=noisy,
                    volume=bar.volume,
                    available_at=bar.available_at,
                )
            )
        scrambled[symbol] = out
    return scrambled
