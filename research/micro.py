"""Discrete $100 micro-capital spot simulator (P10.6).

Unlike the continuous research engine, this simulator enforces the practical
constraints of a $100 Binance spot account:

* max $10 (10% of initial capital) per symbol target;
* min order notional $5 for entries / non-full rebalances;
* full exits are allowed even when the remaining notional is below $5
  (assumption: reduce/convert dust);
* next-bar-open execution with fee + slippage;
* hard 8% stop / 16% target per position checked at daily close and executed at
  the next open (no lookahead); forced exits block same-open re-entry.

It is intentionally narrow: spot long-only, no funding cost (funding is only
the signal filter inside the strategy).
"""

from __future__ import annotations

from dataclasses import dataclass

from research.engine import Config, HistoryView, align_bars, buy_and_hold, run_backtest
from research.metrics import (
    deflated_sharpe,
    kurtosis,
    max_drawdown,
    performance,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)


@dataclass(frozen=True)
class MicroConfig:
    initial_cash: float = 100.0
    max_position_dollars: float = 10.0
    min_notional: float = 5.0
    fee_rate: float = 0.0010
    slippage: float = 0.0005
    stop_pct: float = 0.08
    target_r: float = 2.0


def simulate_micro(
    series: dict[str, list],
    strategy,
    config: MicroConfig | None = None,
    periods_per_year: float = 365.0,
) -> dict:
    cfg = config or MicroConfig()
    timeline, aligned = align_bars(series)
    symbols = list(aligned)
    cash = float(cfg.initial_cash)
    units = {symbol: 0.0 for symbol in symbols}
    entry_px: dict[str, float] = {}
    weights_pending: dict[str, float] = {}
    force_exit: set[str] = set()
    trades: list[dict] = []
    equity_curve: list[float] = []

    def execute_sell(symbol: str, qty: float, open_price: float, ts: int, reason: str) -> None:
        nonlocal cash
        if qty <= 0:
            return
        price = open_price * (1.0 - cfg.slippage)
        proceeds = qty * price
        fee = proceeds * cfg.fee_rate
        cash += proceeds - fee
        units[symbol] -= qty
        if units[symbol] <= 1e-12:
            units[symbol] = 0.0
            entry_px.pop(symbol, None)
        trades.append(
            {
                "timestamp": ts,
                "symbol": symbol,
                "side": "sell",
                "qty": qty,
                "price": price,
                "value": proceeds,
                "fee": fee,
                "reason": reason,
            }
        )

    for idx, ts in enumerate(timeline):
        opens = {symbol: float(aligned[symbol][idx].open) for symbol in symbols}

        # Execute decisions from previous close at today's open.
        if weights_pending or force_exit:
            equity_open = cash + sum(units[symbol] * opens[symbol] for symbol in symbols)
            # 1. Forced full exits (stop/target/signal zero handled below).
            for symbol in list(force_exit):
                if units[symbol] > 0:
                    execute_sell(symbol, units[symbol], opens[symbol], ts, "stop/target")

            targets = {}
            for symbol in symbols:
                weight = max(0.0, float(weights_pending.get(symbol, 0.0)))
                if symbol in force_exit:
                    weight = 0.0
                targets[symbol] = min(weight * equity_open, cfg.max_position_dollars) if weight > 0 else 0.0

            # 2. Sells first so cash is available for buys.
            for symbol in symbols:
                current = units[symbol] * opens[symbol]
                target = targets[symbol]
                if target >= current or units[symbol] <= 0:
                    continue
                delta = current - target
                if target == 0.0:
                    execute_sell(symbol, units[symbol], opens[symbol], ts, "signal")
                elif delta >= cfg.min_notional:
                    qty = min(units[symbol], delta / opens[symbol])
                    execute_sell(symbol, qty, opens[symbol], ts, "rebalance")

            # 3. Buys only if the dollar delta clears the min notional.
            for symbol in symbols:
                current = units[symbol] * opens[symbol]
                target = targets[symbol]
                delta = target - current
                if target < cfg.min_notional or delta < cfg.min_notional:
                    continue
                price = opens[symbol] * (1.0 + cfg.slippage)
                qty = delta / price
                cost = qty * price
                fee = cost * cfg.fee_rate
                if cost + fee > cash:
                    if cash <= 0:
                        continue
                    scale = cash / (cost + fee)
                    qty *= scale
                    cost *= scale
                    fee *= scale
                if qty <= 0:
                    continue
                old_qty = units[symbol]
                if old_qty > 0 and symbol in entry_px:
                    entry_px[symbol] = (entry_px[symbol] * old_qty + price * qty) / (old_qty + qty)
                else:
                    entry_px[symbol] = price
                cash -= cost + fee
                units[symbol] += qty
                trades.append(
                    {
                        "timestamp": ts,
                        "symbol": symbol,
                        "side": "buy",
                        "qty": qty,
                        "price": price,
                        "value": cost,
                        "fee": fee,
                        "reason": "signal",
                    }
                )

        closes = {symbol: float(aligned[symbol][idx].close) for symbol in symbols}
        equity = cash + sum(units[symbol] * closes[symbol] for symbol in symbols)
        equity_curve.append(equity)

        # Stops/targets checked at close -> forced exit at next open.
        new_force: set[str] = set()
        for symbol in symbols:
            if units[symbol] <= 0 or symbol not in entry_px:
                continue
            entry = entry_px[symbol]
            stop = entry * (1.0 - cfg.stop_pct)
            target = entry * (1.0 + cfg.stop_pct * cfg.target_r)
            if closes[symbol] <= stop or closes[symbol] >= target:
                new_force.add(symbol)

        history = HistoryView(aligned, idx)
        raw_weights = strategy(history) or {}
        weights_pending = {}
        for symbol in symbols:
            weight = float(raw_weights.get(symbol, 0.0)) if symbol not in new_force else 0.0
            weights_pending[symbol] = max(0.0, weight)
        force_exit = new_force

    returns = returns_from_equity(equity_curve)
    metrics = performance(equity_curve, periods_per_year)
    sr = sharpe_per_period(returns) or 0.0
    dsr = deflated_sharpe(
        sr,
        len(returns),
        skewness(returns),
        kurtosis(returns),
        trials=1,
        trial_sr_variance=0.0,
    )
    total_fees = sum(trade["fee"] for trade in trades)
    result = {
        "timeline": timeline,
        "equity": equity_curve,
        "returns": returns,
        "trades": trades,
        "trades_count": len(trades),
        "fees_total": total_fees,
        "sharpe_per_period": sr,
        "skew": skewness(returns),
        "kurt": kurtosis(returns),
        "dsr": dsr["dsr"],
        "psr_zero": dsr["psr_zero"],
        "max_drawdown": max_drawdown(equity_curve),
        "metrics": metrics,
        "final_equity": equity_curve[-1] if equity_curve else cfg.initial_cash,
    }
    return result


def btc_benchmark(series: dict[str, list], config: MicroConfig | None = None) -> dict:
    cfg = config or MicroConfig()
    btc = {"BTCUSDT": series["BTCUSDT"]}
    engine_cfg = Config(
        initial_cash=cfg.initial_cash,
        fee_rate=cfg.fee_rate,
        slippage=cfg.slippage,
        max_weight=1.0,
        max_total_weight=1.0,
        rebalance_threshold=0.0,
    )
    outcome = run_backtest(btc, buy_and_hold("BTCUSDT"), engine_cfg)
    metrics = performance(outcome.equity, 365.0)
    return {
        "initial_cash": cfg.initial_cash,
        "final_equity": outcome.equity[-1],
        "metrics": metrics,
        "trades": len(outcome.trades),
    }
