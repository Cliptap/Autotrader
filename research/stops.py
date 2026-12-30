"""Stop-loss overlay simulator for the daily research engine (P10.7).

Replicates the engine's next-open target rebalancing (sells first, threshold,
fees/slippage) while adding an optional per-position stop:

* ``none``: no stop (must reproduce ``research.engine.run_backtest`` exactly)
* ``fixed``: stop = average entry * (1 - stop_pct)
* ``trailing``: stop = highest close since entry * (1 - stop_pct)
* ``atr``: Chandelier-style stop = highest high since entry - multiplier * ATR
  (simple average of the last ``atr_window`` true ranges, including today)

A stop is checked at the daily close and executed at the next open. After a
stop the symbol is blocked (target 0) until the raw strategy weight for that
symbol returns to 0; then it can re-enter on a fresh signal.
"""

from __future__ import annotations

from dataclasses import dataclass

from research.engine import (
    Config,
    HistoryView,
    Trade,
    align_bars,
    normalize_target,
)
from research.metrics import (
    kurtosis,
    max_drawdown,
    performance,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)


@dataclass(frozen=True)
class StopConfig:
    mode: str = "none"  # none | fixed | trailing | atr
    stop_pct: float = 0.08
    atr_window: int = 14
    atr_multiplier: float = 3.0


def true_ranges(bars: list) -> list[float]:
    values: list[float] = []
    previous_close = None
    for bar in bars:
        if previous_close is None:
            tr = bar.high - bar.low
        else:
            tr = max(
                bar.high - bar.low,
                abs(bar.high - previous_close),
                abs(bar.low - previous_close),
            )
        values.append(float(tr))
        previous_close = bar.close
    return values


def atr_series(bars: list, window: int = 14) -> list[float | None]:
    trs = true_ranges(bars)
    out: list[float | None] = [None] * len(bars)
    for index in range(window - 1, len(bars)):
        chunk = trs[index - window + 1 : index + 1]
        out[index] = sum(chunk) / len(chunk)
    return out


def simulate_with_stop(
    series: dict[str, list],
    strategy,
    config: Config | None = None,
    stop: StopConfig | None = None,
) -> dict:
    config = config or Config()
    stop = stop or StopConfig()
    if stop.mode not in ("none", "fixed", "trailing", "atr"):
        raise ValueError(f"stop mode inválido: {stop.mode}")
    timeline, aligned = align_bars(series)
    if len(timeline) < 2:
        raise ValueError("se necesitan al menos 2 barras alineadas")
    symbols = list(aligned)
    atr_by_symbol = (
        {symbol: atr_series(aligned[symbol], stop.atr_window) for symbol in symbols}
        if stop.mode == "atr"
        else {}
    )

    cash = float(config.initial_cash)
    units = {symbol: 0.0 for symbol in symbols}
    entry_px: dict[str, float] = {}
    peak_close: dict[str, float] = {}
    peak_high: dict[str, float] = {}
    stopped: set[str] = set()
    pending: dict[str, float] | None = None
    forced_exit: set[str] = set()
    equity_curve: list[float] = []
    trades: list[Trade] = []
    stop_events: list[dict] = []

    for idx, ts in enumerate(timeline):
        today = {symbol: aligned[symbol][idx] for symbol in symbols}
        opens = {symbol: float(today[symbol].open) for symbol in symbols}

        if pending is not None:
            equity_open = cash + sum(units[symbol] * opens[symbol] for symbol in symbols)
            threshold = config.rebalance_threshold * equity_open
            # Sells first (signal exits and forced stop exits).
            for symbol in symbols:
                if units[symbol] <= 0:
                    continue
                desired = pending.get(symbol, 0.0) * equity_open
                current = units[symbol] * opens[symbol]
                delta = desired - current
                force_full = symbol in forced_exit or desired <= 0.0
                if delta < -threshold or (force_full and symbol in forced_exit):
                    price = opens[symbol] * (1 - config.slippage)
                    qty = units[symbol] if desired <= 0.0 else min(units[symbol], (-delta) / opens[symbol])
                    if qty > 0:
                        value = qty * price
                        fee = value * config.fee_for(symbol)
                        cash += value - fee
                        units[symbol] -= qty
                        trades.append(Trade(ts, symbol, "sell", qty, price, value, fee))
                        if units[symbol] <= 1e-12:
                            units[symbol] = 0.0
                            entry_px.pop(symbol, None)
                            peak_close.pop(symbol, None)
                            peak_high.pop(symbol, None)
            # Buys
            for symbol in symbols:
                desired = pending.get(symbol, 0.0) * equity_open
                current = units[symbol] * opens[symbol]
                delta = desired - current
                if delta <= threshold:
                    continue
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
                old_qty = units[symbol]
                if old_qty > 0 and symbol in entry_px:
                    entry_px[symbol] = (
                        entry_px[symbol] * old_qty + price * qty
                    ) / (old_qty + qty)
                else:
                    entry_px[symbol] = price
                cash -= cost + fee
                units[symbol] += qty
                trades.append(Trade(ts, symbol, "buy", qty, price, cost, fee))
            pending = None

        closes = {symbol: float(today[symbol].close) for symbol in symbols}
        # Funding charge (same semantics as engine).
        for symbol in symbols:
            rate = config.funding.get(symbol, {}).get(ts)
            if rate and units[symbol] > 0:
                cash -= units[symbol] * closes[symbol] * rate

        for symbol in symbols:
            if units[symbol] > 0:
                peak_close[symbol] = max(peak_close.get(symbol, closes[symbol]), closes[symbol])
                peak_high[symbol] = max(peak_high.get(symbol, float(today[symbol].high)), float(today[symbol].high))

        equity = cash + sum(units[symbol] * closes[symbol] for symbol in symbols)
        equity_curve.append(equity)

        stop_hits: set[str] = set()
        if stop.mode != "none":
            for symbol in symbols:
                if units[symbol] <= 0 or symbol not in entry_px:
                    continue
                level: float | None = None
                if stop.mode == "fixed":
                    level = entry_px[symbol] * (1.0 - stop.stop_pct)
                elif stop.mode == "trailing":
                    level = peak_close[symbol] * (1.0 - stop.stop_pct)
                elif stop.mode == "atr":
                    atr = atr_by_symbol[symbol][idx]
                    if atr is not None:
                        level = peak_high[symbol] - stop.atr_multiplier * atr
                if level is not None and closes[symbol] <= level:
                    stop_hits.add(symbol)
                    stop_events.append(
                        {
                            "timestamp": ts,
                            "symbol": symbol,
                            "close": closes[symbol],
                            "stop": level,
                        }
                    )

        raw_weights = strategy(HistoryView(aligned, idx)) or {}
        for symbol in list(stopped):
            if float(raw_weights.get(symbol, 0.0)) <= 1e-12:
                stopped.discard(symbol)
        stopped.update(stop_hits)
        filtered = {
            symbol: (0.0 if symbol in stopped else float(raw_weights.get(symbol, 0.0)))
            for symbol in symbols
        }
        pending = normalize_target(filtered, symbols, config)
        forced_exit = set(stop_hits)

    returns = returns_from_equity(equity_curve)
    metrics = performance(equity_curve, 365.0)
    sr = sharpe_per_period(returns) or 0.0
    return {
        "timeline": timeline,
        "equity": equity_curve,
        "trades": trades,
        "stop_events": stop_events,
        "returns": returns,
        "metrics": metrics,
        "max_drawdown": max_drawdown(equity_curve),
        "sharpe_per_period": sr,
        "skew": skewness(returns),
        "kurt": kurtosis(returns),
    }
