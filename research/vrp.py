"""Synthetic short-variance VRP proxy from DVOL (Deribit) and spot closes.

This is a **feasibility proxy**, not a tradable strategy: Deribit's free public
API has DVOL history but no historical option chain. Each non-overlapping
window starts at date ``t``, sells a 30-day variance swap at ``K = DVOL_t`` and
settles at realized variance from spot daily log returns over (t, t+N]. Payoff
is vega-normalized in volatility points:

    gross = (K^2 - RV^2) / (2 K)        (positive = gain for the short)

and a fixed cost in vol points is subtracted per cycle. See
``research/hypotheses/deribit-vrp-2026-12-23.md``.
"""

from __future__ import annotations

import csv
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from research.metrics import deflated_sharpe, kurtosis, skewness

MS_PER_DAY = 86_400_000


def load_dvol_csv(path: str | Path) -> dict[date, float]:
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"no existe {source}")
    out: dict[date, float] = {}
    with source.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            try:
                ts_ms = int(row["timestamp"])
                out[datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).date()] = float(row["close"])
            except (KeyError, TypeError, ValueError):
                continue
    return out


def closes_by_day(bars: list) -> dict[date, float]:
    return {
        datetime.fromtimestamp(bar.timestamp / 1000, tz=timezone.utc).date(): float(bar.close)
        for bar in bars
    }


def realized_vol(closes: dict[date, float], start: date, days: int = 30) -> float | None:
    """Annualized realized vol (%) from daily log returns over (start, start+N]."""
    if days <= 0:
        return None
    total = 0.0
    previous = closes.get(start)
    if previous is None or previous <= 0:
        return None
    for offset in range(1, days + 1):
        day = start + timedelta(days=offset)
        close = closes.get(day)
        if close is None or close <= 0:
            return None
        total += math.log(close / previous) ** 2
        previous = close
    return 100.0 * math.sqrt((365.0 / days) * total)


def vrp_windows(
    dvol: dict[date, float],
    closes: dict[date, float],
    start: date,
    cycle_days: int = 30,
    cost_points: float = 2.0,
) -> list[dict]:
    """Non-overlapping short-variance cycles from ``start`` while prices exist."""
    if not closes:
        return []
    last_price_day = max(closes)
    out: list[dict] = []
    current = start
    while current + timedelta(days=cycle_days) <= last_price_day:
        strike = dvol.get(current)
        rv = realized_vol(closes, current, cycle_days)
        if strike is not None and strike > 0 and rv is not None:
            gross = (strike * strike - rv * rv) / (2.0 * strike)
            out.append(
                {
                    "start": current,
                    "maturity": current + timedelta(days=cycle_days),
                    "dvol": strike,
                    "rv": rv,
                    "gross": gross,
                    "net": gross - cost_points,
                }
            )
        current += timedelta(days=cycle_days)
    return out


def _max_drawdown_points(values: list[float]) -> float:
    cumulative = 0.0
    peak = 0.0
    worst = 0.0
    for value in values:
        cumulative += value
        peak = max(peak, cumulative)
        worst = min(worst, cumulative - peak)
    return abs(worst)


def series_stats(values: list[float], periods_per_year: float, cost_points: float = 2.0) -> dict:
    n = len(values)
    if n == 0:
        return {"n": 0}
    mean = sum(values) / n
    median = sorted(values)[n // 2] if n % 2 else (
        sorted(values)[n // 2 - 1] + sorted(values)[n // 2]
    ) / 2.0
    variance_ = sum((v - mean) ** 2 for v in values) / (n - 1) if n > 1 else 0.0
    std = math.sqrt(variance_)
    sr = mean / std if std > 0 else 0.0
    sk = skewness(values)
    ku = kurtosis(values)
    dsr = deflated_sharpe(
        sr,
        n,
        sk,
        ku,
        trials=1,
        trial_sr_variance=0.0,
    ) if n > 1 and std > 0 else {"sr0": 0.0, "dsr": 0.0, "psr_zero": 0.0}
    return {
        "n": n,
        "mean_gross": mean + cost_points,
        "mean_net": mean,
        "median_net": median,
        "std": std,
        "hit_rate_net": sum(1 for v in values if v > 0) / n,
        "sharpe_per_period": sr,
        "sharpe_annual": sr * math.sqrt(periods_per_year),
        "max_drawdown_points": _max_drawdown_points(values),
        "worst_cycle": min(values),
        "best_cycle": max(values),
        "skew": sk,
        "kurtosis": ku,
        "dsr_single_trial": dsr["dsr"],
        "psr_zero": dsr["psr_zero"],
    }


def evaluate_vrp(
    dvol_by_currency: dict[str, dict[date, float]],
    closes_by_currency: dict[str, dict[date, float]],
    start: date,
    cycle_days: int = 30,
    cost_points: float = 2.0,
) -> dict:
    periods_per_year = 365.0 / cycle_days
    per_asset: dict[str, dict] = {}
    windows_by_currency: dict[str, list[dict]] = {}
    for currency, dvol in dvol_by_currency.items():
        windows = vrp_windows(dvol, closes_by_currency[currency], start, cycle_days, cost_points)
        windows_by_currency[currency] = windows
        per_asset[currency] = {
            "windows": windows,
            "stats": series_stats([w["net"] for w in windows], periods_per_year, cost_points),
        }

    # 50/50 portfolio per window start date (matched across currencies).
    if len(windows_by_currency) == 2:
        first, second = list(windows_by_currency)
        map_a = {w["start"]: w["net"] for w in windows_by_currency[first]}
        map_b = {w["start"]: w["net"] for w in windows_by_currency[second]}
        common = sorted(set(map_a) & set(map_b))
        portfolio_values = [0.5 * (map_a[d] + map_b[d]) for d in common]
        portfolio = {
            "window_starts": [d.isoformat() for d in common],
            "stats": series_stats(portfolio_values, periods_per_year, cost_points),
        }
    else:
        only = list(windows_by_currency)
        portfolio = {
            "stats": series_stats(
                [w["net"] for w in windows_by_currency[only[0]]], periods_per_year, cost_points
            )
        } if only else {"stats": {"n": 0}}
        portfolio["window_starts"] = [w["start"].isoformat() for w in windows_by_currency[only[0]]] if only else []

    sensitivity: dict[str, dict] = {}
    for cost in (0.0, 1.0, 2.0, 4.0):
        vals = []
        if len(windows_by_currency) == 2:
            first, second = list(windows_by_currency)
            map_a = {w["start"]: w["gross"] for w in windows_by_currency[first]}
            map_b = {w["start"]: w["gross"] for w in windows_by_currency[second]}
            common = sorted(set(map_a) & set(map_b))
            vals = [0.5 * (map_a[d] + map_b[d]) - cost for d in common]
        elif windows_by_currency:
            vals = [w["gross"] - cost for w in next(iter(windows_by_currency.values()))]
        sensitivity[f"cost_{cost:g}"] = series_stats(vals, periods_per_year, cost)
    return {
        "start": start.isoformat(),
        "cycle_days": cycle_days,
        "cost_points": cost_points,
        "per_asset": per_asset,
        "portfolio": portfolio,
        "sensitivity": sensitivity,
    }


def suggested_verdict(evaluation: dict) -> str:
    portfolio = evaluation["portfolio"]["stats"]
    per_asset = {c: data["stats"] for c, data in evaluation["per_asset"].items()}
    ok = (
        portfolio.get("n", 0) >= 10
        and portfolio.get("mean_net", -1) > 0
        and portfolio.get("hit_rate_net", 0) >= 0.55
        and portfolio.get("sharpe_annual", 0) >= 0.5
        and portfolio.get("dsr_single_trial", 0) >= 0.95
        and all(
            stats.get("mean_net", -1) > 0 and stats.get("hit_rate_net", 0) >= 0.55
            for stats in per_asset.values()
        )
    )
    return "candidate" if ok else "reject"
