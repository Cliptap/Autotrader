"""Delta-neutral perpetual funding carry research model.

Simplified first test of collecting perpetual funding with spot long + perp
short of equal notional. It assumes zero basis/liquidation risk and ignores
margin/collateral; costs are explicit entry/exit fees on notional. This is a
research model, not an executable two-leg venue module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from research.data import load_funding
from research.metrics import (
    kurtosis,
    performance,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)


@dataclass(frozen=True)
class CarryConfig:
    symbols: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT")
    start: date = date(2020, 9, 22)
    end: date = date(2026, 11, 30)
    notional_pct: float = 0.25
    entry_fee: float = 0.0015
    exit_fee: float = 0.0015
    initial_equity: float = 10_000.0


def daily_funding(directory: Path, symbols: tuple[str, ...] | list[str]) -> dict[str, dict[date, float]]:
    """Sum the 8h funding rates per UTC day for each symbol."""
    out: dict[str, dict[date, float]] = {}
    for symbol in symbols:
        rates = load_funding(Path(directory) / f"{symbol}.csv")
        by_day: dict[date, float] = {}
        for timestamp_ms, rate in rates.items():
            day = datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC).date()
            by_day[day] = by_day.get(day, 0.0) + float(rate)
        out[symbol.upper()] = by_day
    return out


def simulate_carry(funding_by_symbol: dict[str, dict[date, float]], config: CarryConfig) -> dict:
    symbols = [symbol.upper() for symbol in config.symbols]
    if not symbols:
        raise ValueError("sin símbolos")
    dates = [
        day
        for day in sorted({day for rates in funding_by_symbol.values() for day in rates})
        if config.start <= day <= config.end
    ]
    if not dates:
        raise ValueError("sin días de funding en el rango")

    notional = config.initial_equity * config.notional_pct
    entry_cost = notional * config.entry_fee * len(symbols)
    exit_cost = notional * config.exit_fee * len(symbols)

    equity = config.initial_equity
    equity_curve: list[float] = [equity]
    daily_flows: list[float] = []
    funding_days: list[float] = []
    per_symbol_total: dict[str, float] = {}
    positive_funding_days = 0

    for symbol in symbols:
        rates = funding_by_symbol.get(symbol, {})
        total = sum(rates.get(day, 0.0) for day in dates)
        per_symbol_total[symbol] = total

    for index, day in enumerate(dates):
        funding = 0.0
        for symbol in symbols:
            funding += notional * funding_by_symbol.get(symbol, {}).get(day, 0.0)
        funding_days.append(funding)
        if funding > 0:
            positive_funding_days += 1
        flow = funding
        if index == 0:
            flow -= entry_cost
        if index == len(dates) - 1:
            flow -= exit_cost
        daily_flows.append(flow)
        equity += flow
        equity_curve.append(equity)

    returns = returns_from_equity(equity_curve)
    metrics = performance(equity_curve, 365.0)
    sr = sharpe_per_period(returns) or 0.0
    daily_win_rate = sum(1 for flow in daily_flows if flow > 0) / len(daily_flows)
    return {
        "symbols": symbols,
        "days": len(dates),
        "start": dates[0].isoformat(),
        "end": dates[-1].isoformat(),
        "initial_equity": config.initial_equity,
        "final_equity": equity_curve[-1],
        "entry_cost": entry_cost,
        "exit_cost": exit_cost,
        "metrics": metrics,
        "sharpe_per_period": sr,
        "returns": returns,
        "skew": skewness(returns),
        "kurtosis": kurtosis(returns),
        "funding_positive_day_rate": positive_funding_days / len(dates),
        "daily_win_rate": daily_win_rate,
        "funding_total_usd": sum(funding_days),
        "per_symbol_funding_rate_sum": per_symbol_total,
        "equity_curve": equity_curve,
    }


def date_range(start: str | date, end: str | date) -> tuple[date, date]:
    if isinstance(start, str):
        start = date.fromisoformat(start)
    if isinstance(end, str):
        end = date.fromisoformat(end)
    return start, end


# ─── REAL BASIS / MARGIN MODEL ─────────────────────────────
@dataclass(frozen=True)
class CarryBasisConfig:
    symbols: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT")
    start: date = date(2020, 9, 22)
    end: date = date(2026, 11, 30)
    target_notional_pct: float = 0.20
    spot_fee: float = 0.0010
    spot_slippage: float = 0.0002
    perp_fee: float = 0.0005
    perp_slippage: float = 0.0002
    initial_margin_rate: float = 0.20
    maintenance_margin_rate: float = 0.10
    liquidation_fee: float = 0.005
    initial_equity: float = 10_000.0
    rebalance: bool = False
    rebalance_band: float = 0.05
    intrabar: bool = False
    # Optional portfolio-level risk overlay (P10.10). Requires rebalance=True.
    risk_overlay: str = "none"  # none | drawdown | vol
    drawdown_trigger: float = 0.04
    drawdown_recovery: float = 0.02
    vol_window: int = 20
    vol_trigger: float = 0.03
    vol_recovery: float = 0.025
    deleverage_factor: float = 0.5


def _bars_by_day(bars: list) -> dict[date, object]:
    return {datetime.fromtimestamp(bar.timestamp / 1000, tz=UTC).date(): bar for bar in bars}


def _rebalance_pairs(
    positions: dict[str, dict[str, float]],
    cash: float,
    equity: float,
    spot_maps: dict[str, dict[date, object]],
    perp_maps: dict[str, dict[date, object]],
    day: date,
    config: CarryBasisConfig,
    target_notional_pct: float | None = None,
) -> tuple[float, float, int]:
    """Rebalance each pair toward target notional % of current equity.

    Symmetric: trims or adds both legs (spot long + perp short) to keep the
    perp notional at the target % of current equity and stay delta-neutral.
    Only trades when the relative qty deviation exceeds ``rebalance_band``.
    Returns ``(cash, fees, trades)``.
    """
    fees = 0.0
    trades = 0
    target_pct = config.target_notional_pct if target_notional_pct is None else target_notional_pct
    for symbol, pos in positions.items():
        perp_close = float(perp_maps[symbol][day].close)
        spot_close = float(spot_maps[symbol][day].close)
        qty = pos["qty"]
        target_notional = equity * target_pct
        target_qty = target_notional / perp_close if perp_close > 0 else 0.0
        if qty <= 0 or abs(target_qty - qty) / qty <= config.rebalance_band:
            continue
        trades += 1
        delta = target_qty - qty
        if delta < 0:
            reduce = -delta
            spot_sell = reduce * spot_close * (1.0 - config.spot_slippage)
            spot_fee = spot_sell * config.spot_fee
            perp_buy = perp_close * (1.0 + config.perp_slippage)
            perp_pnl = reduce * (pos["perp_entry"] - perp_buy)
            perp_fee = reduce * perp_buy * config.perp_fee
            cash += spot_sell - spot_fee + perp_pnl - perp_fee
            fees += spot_fee + perp_fee
        else:
            add = delta
            spot_buy = add * spot_close * (1.0 + config.spot_slippage)
            spot_fee = spot_buy * config.spot_fee
            perp_sell = perp_close * (1.0 - config.perp_slippage)
            perp_fee = add * perp_sell * config.perp_fee
            pos["perp_entry"] = (qty * pos["perp_entry"] + add * perp_sell) / (qty + add)
            cash -= spot_buy + spot_fee + perp_fee
            fees += spot_fee + perp_fee
        pos["qty"] = target_qty
    return cash, fees, trades


def simulate_carry_basis(
    spot_series: dict[str, list],
    perp_series: dict[str, list],
    funding_by_symbol: dict[str, dict[date, float]],
    config: CarryBasisConfig,
) -> dict:
    """Always-on delta-neutral spot long + perp short with basis, margin and fees.

    Entry at the first common day's open (spot sold/bought with slippage and fee,
    perp traded with slippage and fee). Daily mark at close; funding is accrued
    on the previous day's perp close (no lookahead). Cross-margin account:
    equity = cash + spot market value + short-perp unrealized PnL; initial
    margin check at entry; liquidation of both legs at close if equity falls
    below maintenance margin * perp notional.
    """
    symbols = [symbol.upper() for symbol in config.symbols]
    if not symbols:
        raise ValueError("sin símbolos")
    if config.risk_overlay not in ("none", "drawdown", "vol"):
        raise ValueError(f"risk_overlay inválido: {config.risk_overlay}")
    if config.risk_overlay != "none" and not config.rebalance:
        raise ValueError("risk_overlay requiere rebalance=True")
    if not 0.0 < config.deleverage_factor <= 1.0:
        raise ValueError("deleverage_factor debe estar en (0, 1]")
    spot_maps = {symbol: _bars_by_day(spot_series.get(symbol, [])) for symbol in symbols}
    perp_maps = {symbol: _bars_by_day(perp_series.get(symbol, [])) for symbol in symbols}
    missing_spot = [symbol for symbol in symbols if not spot_maps[symbol]]
    missing_perp = [symbol for symbol in symbols if not perp_maps[symbol]]
    if missing_spot or missing_perp:
        raise ValueError(f"faltan datos spot={missing_spot} perp={missing_perp}")
    common: set[date] | None = None
    for symbol in symbols:
        dates = set(spot_maps[symbol]) & set(perp_maps[symbol])
        common = dates if common is None else common & dates
    days = sorted(day for day in (common or set()) if config.start <= day <= config.end)
    if len(days) < 2:
        raise ValueError("menos de 2 días comunes en el rango")

    first, last = days[0], days[-1]
    lot = config.initial_equity * config.target_notional_pct
    cash = config.initial_equity
    positions: dict[str, dict[str, float]] = {}
    entry_fees = 0.0
    for symbol in symbols:
        spot_open = float(spot_maps[symbol][first].open)
        perp_open = float(perp_maps[symbol][first].open)
        qty = lot / perp_open
        spot_fill = spot_open * (1.0 + config.spot_slippage)
        perp_fill = perp_open * (1.0 - config.perp_slippage)
        spot_cost = qty * spot_fill
        spot_fee = spot_cost * config.spot_fee
        perp_fee = qty * perp_fill * config.perp_fee
        cash -= spot_cost + spot_fee + perp_fee
        entry_fees += spot_fee + perp_fee
        positions[symbol] = {
            "qty": qty,
            "spot_entry": spot_fill,
            "perp_entry": perp_fill,
            "spot_cost": spot_cost,
            "perp_fee": perp_fee,
        }

    def market_equity(day: date) -> tuple[float, float, float]:
        spot_value = sum(positions[s]["qty"] * float(spot_maps[s][day].close) for s in symbols)
        perp_unreal = sum(
            positions[s]["qty"] * (positions[s]["perp_entry"] - float(perp_maps[s][day].close))
            for s in symbols
        )
        perp_notional = sum(positions[s]["qty"] * float(perp_maps[s][day].close) for s in symbols)
        return cash + spot_value + perp_unreal, spot_value, perp_notional

    equity, _spot_value, perp_notional = market_equity(first)
    initial_margin = config.initial_margin_rate * perp_notional
    if equity < initial_margin:
        raise ValueError(f"margen inicial insuficiente: equity {equity:.2f} < {initial_margin:.2f}")

    equity_curve: list[float] = [config.initial_equity]
    funding_days: list[float] = []
    daily_flows: list[float] = []
    prev_perp_close = {s: float(perp_maps[s][first].open) for s in symbols}
    total_funding = 0.0
    total_exit_fees = 0.0
    total_rebalance_fees = 0.0
    rebalance_trades = 0
    intrabar_breach_days = 0
    liquidated = False
    liquidation_day: str | None = None
    margin_call_days = 0
    min_margin_ratio = equity / perp_notional if perp_notional > 0 else float("inf")
    funding_observed_days = 0
    positive_funding_days = 0
    flat_after_liquidation = False
    peak_equity = config.initial_equity
    risk_off = False
    risk_off_days = 0
    risk_off_switches = 0
    realized_returns: list[float] = []

    for index, day in enumerate(days):
        if flat_after_liquidation:
            equity_curve.append(equity)
            funding_days.append(0.0)
            daily_flows.append(0.0)
            continue

        funding = 0.0
        funding_observed = False
        if index > 0:
            for symbol in symbols:
                day_rates = funding_by_symbol.get(symbol, {})
                if day in day_rates:
                    funding_observed = True
                    funding += positions[symbol]["qty"] * prev_perp_close[symbol] * day_rates[day]
            if funding_observed:
                funding_observed_days += 1
                if funding > 0:
                    positive_funding_days += 1
            cash += funding
            total_funding += funding
        funding_days.append(funding)

        if index == len(days) - 1:
            # Close both legs at the final close.
            exit_fees = 0.0
            for symbol in symbols:
                qty = positions[symbol]["qty"]
                spot_close = float(spot_maps[symbol][day].close)
                perp_close = float(perp_maps[symbol][day].close)
                spot_sell = qty * spot_close * (1.0 - config.spot_slippage)
                spot_fee = spot_sell * config.spot_fee
                perp_buy = perp_close * (1.0 + config.perp_slippage)
                perp_pnl = qty * (positions[symbol]["perp_entry"] - perp_buy)
                perp_fee = qty * perp_buy * config.perp_fee
                cash += spot_sell - spot_fee + perp_pnl - perp_fee
                exit_fees += spot_fee + perp_fee
            total_exit_fees = exit_fees
            equity = cash
            equity_curve.append(equity)
            daily_flows.append(equity - equity_curve[-2])
            break

        equity, _spot_value, perp_notional = market_equity(day)

        if config.intrabar:
            worst_spot = sum(positions[s]["qty"] * float(spot_maps[s][day].low) for s in symbols)
            worst_perp_unreal = sum(
                positions[s]["qty"] * (positions[s]["perp_entry"] - float(perp_maps[s][day].high))
                for s in symbols
            )
            worst_equity = cash + worst_spot + worst_perp_unreal
            worst_notional = sum(positions[s]["qty"] * float(perp_maps[s][day].high) for s in symbols)
            if worst_notional > 0 and worst_equity < config.maintenance_margin_rate * worst_notional:
                intrabar_breach_days += 1

        if config.risk_overlay != "none":
            previous_close_equity = equity_curve[-1]
            if config.risk_overlay == "drawdown":
                drawdown = 1.0 - equity / peak_equity if peak_equity > 0 else 0.0
                if not risk_off and drawdown >= config.drawdown_trigger:
                    risk_off = True
                    risk_off_switches += 1
                elif risk_off and drawdown <= config.drawdown_recovery:
                    risk_off = False
                    risk_off_switches += 1
            elif config.risk_overlay == "vol" and index > 0 and previous_close_equity > 0:
                realized_returns.append(equity / previous_close_equity - 1.0)
                if len(realized_returns) >= config.vol_window:
                    window = realized_returns[-config.vol_window :]
                    mean = sum(window) / len(window)
                    var = sum((value - mean) ** 2 for value in window) / (len(window) - 1)
                    realized_vol = (var ** 0.5) * (365.0 ** 0.5)
                    if not risk_off and realized_vol >= config.vol_trigger:
                        risk_off = True
                        risk_off_switches += 1
                    elif risk_off and realized_vol <= config.vol_recovery:
                        risk_off = False
                        risk_off_switches += 1

        target_pct = config.target_notional_pct * (config.deleverage_factor if risk_off else 1.0)
        if config.rebalance and equity > 0:
            cash, rebalance_fees, trades = _rebalance_pairs(
                positions, cash, equity, spot_maps, perp_maps, day, config, target_pct
            )
            total_rebalance_fees += rebalance_fees
            rebalance_trades += trades
            equity, _, perp_notional = market_equity(day)

        maintenance = config.maintenance_margin_rate * perp_notional
        initial_required = config.initial_margin_rate * perp_notional
        ratio = equity / perp_notional if perp_notional > 0 else float("inf")
        min_margin_ratio = min(min_margin_ratio, ratio)
        if equity < initial_required:
            margin_call_days += 1
        if equity < maintenance or equity <= 0:
            liquidated = True
            liquidation_day = day.isoformat()
            liquidation_fee_total = 0.0
            for symbol in symbols:
                qty = positions[symbol]["qty"]
                spot_close = float(spot_maps[symbol][day].close)
                perp_close = float(perp_maps[symbol][day].close)
                spot_sell = qty * spot_close * (1.0 - config.spot_slippage)
                spot_fee = spot_sell * config.spot_fee
                perp_buy = perp_close * (1.0 + config.perp_slippage)
                perp_pnl = qty * (positions[symbol]["perp_entry"] - perp_buy)
                perp_fee = qty * perp_buy * config.perp_fee
                liquidation_fee = qty * perp_close * config.liquidation_fee
                liquidation_fee_total += liquidation_fee
                cash += spot_sell - spot_fee + perp_pnl - perp_fee - liquidation_fee
            equity = max(0.0, cash)
            total_exit_fees = liquidation_fee_total
            equity_curve.append(equity)
            daily_flows.append(equity - equity_curve[-2])
            flat_after_liquidation = True
        else:
            equity_curve.append(equity)
            daily_flows.append(equity - equity_curve[-2])
            if risk_off:
                risk_off_days += 1
            peak_equity = max(peak_equity, equity)
        prev_perp_close = {s: float(perp_maps[s][day].close) for s in symbols}

    returns = returns_from_equity(equity_curve)
    metrics = performance(equity_curve, 365.0)
    sr = sharpe_per_period(returns) or 0.0
    return {
        "symbols": symbols,
        "days": len(days),
        "start": first.isoformat(),
        "end": last.isoformat(),
        "initial_equity": config.initial_equity,
        "final_equity": equity_curve[-1],
        "entry_fees": entry_fees,
        "exit_fees": total_exit_fees,
        "funding_total_usd": total_funding,
        "initial_margin_required": initial_margin,
        "min_margin_ratio": min_margin_ratio,
        "margin_call_days": margin_call_days,
        "rebalance_fees": total_rebalance_fees,
        "rebalance_trades": rebalance_trades,
        "intrabar_breach_days": intrabar_breach_days,
        "liquidated": liquidated,
        "liquidation_day": liquidation_day,
        "metrics": metrics,
        "sharpe_per_period": sr,
        "returns": returns,
        "skew": skewness(returns),
        "kurtosis": kurtosis(returns),
        "funding_positive_day_rate": positive_funding_days / max(1, funding_observed_days),
        "daily_win_rate": sum(1 for flow in daily_flows if flow > 0) / len(daily_flows),
        "risk_overlay": config.risk_overlay,
        "risk_off_days": risk_off_days,
        "risk_off_switches": risk_off_switches,
        "equity_curve": equity_curve,
    }
