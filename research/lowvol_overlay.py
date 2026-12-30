"""Low-vol monthly strategy with a daily portfolio drawdown overlay (P10.20).

The underlying strategy is re-evaluated monthly (engine-style next-open
execution). Independently, at every daily close the portfolio equity drawdown
from its running peak is checked: crossing the trigger sets risk-off and scales
the next target gross by ``deleverage_factor``; recovering below the recovery
level restores full target. Risk-state changes are executed at the next open.
"""

from __future__ import annotations

from datetime import UTC, datetime

from research.engine import (
    Bar,
    Config,
    HistoryView,
    Trade,
    align_bars,
    normalize_target,
)
from research.metrics import (
    kurtosis,
    performance,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)


def _decision_due(idx: int, timeline: list[int]) -> bool:
    if idx >= len(timeline) - 1:
        return False
    current = datetime.fromtimestamp(timeline[idx] / 1000, tz=UTC)
    following = datetime.fromtimestamp(timeline[idx + 1] / 1000, tz=UTC)
    return (current.year, current.month) != (following.year, following.month)


def simulate_overlay(
    series: dict[str, list[Bar]],
    strategy,
    config: Config | None = None,
    overlay_trigger: float = 0.10,
    overlay_recovery: float = 0.05,
    deleverage_factor: float = 0.5,
) -> dict:
    config = config or Config()
    if not 0 < overlay_recovery < overlay_trigger < 1:
        raise ValueError("requiere 0 < recovery < trigger < 1")
    if not 0 < deleverage_factor <= 1:
        raise ValueError("deleverage_factor debe estar en (0,1]")
    timeline, aligned = align_bars(series)
    if len(timeline) < 2:
        raise ValueError("se necesitan al menos 2 barras alineadas")
    symbols = list(aligned)
    cash = float(config.initial_cash)
    units = {symbol: 0.0 for symbol in symbols}
    base_target: dict[str, float] = {}
    pending: dict[str, float] | None = None
    pending_force = False
    peak_equity = float(config.initial_cash)
    risk_off = False
    risk_off_switches = 0
    risk_off_days = 0
    trades: list[Trade] = []
    equity_curve: list[float] = []

    for idx, ts in enumerate(timeline):
        today = {symbol: aligned[symbol][idx] for symbol in symbols}
        opens = {symbol: float(today[symbol].open) for symbol in symbols}
        if pending is not None:
            equity_open = cash + sum(units[symbol] * opens[symbol] for symbol in symbols)
            threshold = config.rebalance_threshold * equity_open
            for symbol in symbols:
                desired = pending.get(symbol, 0.0) * equity_open
                current = units[symbol] * opens[symbol]
                delta = desired - current
                if delta < -threshold or (pending_force and delta < -1e-12):
                    price = opens[symbol] * (1 - config.slippage)
                    qty = units[symbol] if desired <= 0 else min(units[symbol], (-delta) / opens[symbol])
                    if qty <= 0:
                        continue
                    value = qty * price
                    fee = value * config.fee_for(symbol)
                    cash += value - fee
                    units[symbol] -= qty
                    if units[symbol] <= 1e-12:
                        units[symbol] = 0.0
                    trades.append(Trade(ts, symbol, "sell", qty, price, value, fee))
            for symbol in symbols:
                desired = pending.get(symbol, 0.0) * equity_open
                current = units[symbol] * opens[symbol]
                delta = desired - current
                if delta > threshold or (pending_force and delta > 1e-12):
                    price = opens[symbol] * (1 + config.slippage)
                    qty = delta / price
                    if qty <= 0:
                        continue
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
                    trades.append(Trade(ts, symbol, "buy", qty, price, cost, fee))
            pending = None
            pending_force = False

        closes = {symbol: float(today[symbol].close) for symbol in symbols}
        equity = cash + sum(units[symbol] * closes[symbol] for symbol in symbols)
        equity_curve.append(equity)
        peak_equity = max(peak_equity, equity)
        drawdown = 1.0 - equity / peak_equity if peak_equity > 0 else 0.0
        risk_changed = False
        if not risk_off and drawdown >= overlay_trigger:
            risk_off = True
            risk_changed = True
            risk_off_switches += 1
        elif risk_off and drawdown <= overlay_recovery:
            risk_off = False
            risk_changed = True
            risk_off_switches += 1
        if risk_off:
            risk_off_days += 1

        if _decision_due(idx, timeline):
            raw = strategy(HistoryView(aligned, idx)) or {}
            base_target = normalize_target(raw, symbols, config)
            factor = deleverage_factor if risk_off else 1.0
            pending = {symbol: weight * factor for symbol, weight in base_target.items()}
            pending_force = risk_changed
        elif risk_changed and base_target:
            factor = deleverage_factor if risk_off else 1.0
            pending = {symbol: weight * factor for symbol, weight in base_target.items()}
            pending_force = True

    returns = returns_from_equity(equity_curve)
    metrics = performance(equity_curve, 365.0)
    return {
        "timeline": timeline,
        "equity": equity_curve,
        "trades": trades,
        "returns": returns,
        "metrics": metrics,
        "sharpe_per_period": sharpe_per_period(returns) or 0.0,
        "max_drawdown": metrics.get("max_drawdown"),
        "skew": skewness(returns),
        "kurt": kurtosis(returns),
        "risk_off_days": risk_off_days,
        "risk_off_switches": risk_off_switches,
    }
