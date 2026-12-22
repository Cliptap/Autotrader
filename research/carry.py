"""Delta-neutral perpetual funding carry research model.

Simplified first test of collecting perpetual funding with spot long + perp
short of equal notional. It assumes zero basis/liquidation risk and ignores
margin/collateral; costs are explicit entry/exit fees on notional. This is a
research model, not an executable two-leg venue module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from research.data import load_funding
from research.metrics import kurtosis, performance, returns_from_equity, sharpe_per_period, skewness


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
            day = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).date()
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
