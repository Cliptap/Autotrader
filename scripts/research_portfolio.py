#!/usr/bin/env python3
"""Equal-weight portfolio of three surviving research sleeves (P10.22).

Sleeves: TSMOM combined (t-3eac3b52), carry 11 (t-72368609), macro P10.15
(t-a5029a4a). Common daily window, monthly equal-weight rebalance.

Pre-registered card:
    research/hypotheses/portfolio-sleeves-2026-12-30.md

Usage:
    python scripts/research_portfolio.py
    python scripts/research_portfolio.py --record
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.carry import CarryBasisConfig, daily_funding, simulate_carry_basis
from research.data import load_funding, load_symbols
from research.engine import Config, run_backtest
from research.macro_regime import (
    MacroRegimeParams,
    MacroRegimePortfolioStrategy,
    load_trend_by_day,
)
from research.metrics import (
    deflated_sharpe,
    kurtosis,
    performance,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)
from research.portfolio import (
    combine_equal_monthly,
    correlation,
    daily_returns_from_equity,
)
from research.strategies.tsmom_combined import TsmomOverlayFunding
from research.strategies.tsmom_filters import TsmomFundingParams
from research.strategies.tsmom_overlay import TsmomOverlayParams
from research.trials import record_trial, trial_stats

TSMOM_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
CARRY_SYMBOLS = [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "ADAUSDT", "BCHUSDT",
    "DOGEUSDT", "DOTUSDT", "LINKUSDT", "LTCUSDT", "XRPUSDT",
]
FAMILY = "portfolio_sleeves_1d"


def _date(timestamp_ms: int) -> date:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC).date()


def _metrics(equity: list[float]) -> tuple[dict, list[float], float]:
    metrics = performance(equity, 365.0)
    returns = returns_from_equity(equity)
    sr = sharpe_per_period(returns) or 0.0
    return metrics, returns, sr


def load_tsmom(data_dir: Path) -> tuple[dict, dict[date, float]]:
    raw = load_symbols(data_dir, TSMOM_SYMBOLS, "1d", market="spot")
    start, end = date(2020, 9, 22), date(2026, 12, 20)
    series = {
        symbol: [b for b in bars if start <= _date(b.timestamp) <= end]
        for symbol, bars in raw.items()
    }
    funding = {symbol: load_funding(data_dir / "funding" / f"{symbol}.csv") for symbol in TSMOM_SYMBOLS}
    strategy = TsmomOverlayFunding(
        TSMOM_SYMBOLS,
        overlay_params=TsmomOverlayParams(
            lookbacks=(20, 40, 80), vol_window=30, target_vol=0.10,
            periods_per_year=365.0, max_weight=0.5, max_total_weight=1.0,
        ),
        funding_by_symbol=funding,
        funding_params=TsmomFundingParams(threshold=0.0003, window_ms=86_400_000, exposure_multiplier=0.5),
    )
    config = Config(
        initial_cash=10_000.0, fee_rate=0.001, slippage=0.0005,
        max_weight=0.5, max_total_weight=1.0, rebalance_threshold=0.02,
    )
    result = run_backtest(series, strategy, config)
    metrics, _returns, _ = _metrics(result.equity)
    if abs((metrics.get("total_return") or 0) - 0.40503950287473933) > 1e-6:
        raise RuntimeError(f"TSMOM baseline no coincide: {metrics.get('total_return')}")
    return metrics, daily_returns_from_equity(result.timeline, result.equity)


def load_carry(data_dir: Path) -> tuple[dict, dict[date, float]]:
    spot = load_symbols(data_dir, CARRY_SYMBOLS, "1d", market="spot")
    perp = load_symbols(data_dir, CARRY_SYMBOLS, "1d", market="futures")
    funding = daily_funding(data_dir / "funding", CARRY_SYMBOLS)
    start, end = date(2020, 9, 22), date(2026, 11, 30)
    config = CarryBasisConfig(
        symbols=tuple(CARRY_SYMBOLS), start=start, end=end,
        target_notional_pct=0.80 / len(CARRY_SYMBOLS),
        spot_fee=0.0010, spot_slippage=0.0002, perp_fee=0.0005, perp_slippage=0.0002,
        initial_margin_rate=0.20, maintenance_margin_rate=0.10, liquidation_fee=0.005,
        initial_equity=10_000.0, rebalance=True, rebalance_band=0.05, intrabar=False,
    )
    result = simulate_carry_basis(spot, perp, funding, config)
    metrics = result["metrics"]
    if abs((metrics.get("total_return") or 0) - 0.40670722055492026) > 1e-6:
        raise RuntimeError(f"Carry baseline no coincide: {metrics.get('total_return')}")
    # Reconstruct common daily dates used by simulate_carry_basis.
    spot_days = {
        symbol: {_date(bar.timestamp) for bar in bars} for symbol, bars in spot.items()
    }
    perp_days = {
        symbol: {_date(bar.timestamp) for bar in bars} for symbol, bars in perp.items()
    }
    common = None
    for symbol in CARRY_SYMBOLS:
        dates = spot_days[symbol] & perp_days[symbol]
        common = dates if common is None else common & dates
    days = sorted(day for day in (common or set()) if start <= day <= end)
    curve = result["equity_curve"]
    if len(curve) != len(days) + 1:
        raise RuntimeError(f"carry curve len {len(curve)} != days+1 {len(days) + 1}")
    returns = {
        day: curve[index + 1] / curve[index] - 1.0
        for index, day in enumerate(days)
        if curve[index] > 0
    }
    return metrics, returns


def load_macro(data_dir: Path) -> tuple[dict, dict[date, float]]:
    raw = load_symbols(data_dir, TSMOM_SYMBOLS, "1d", market="spot")
    start, end = date(2020, 9, 22), date(2026, 12, 20)
    series = {
        symbol: [b for b in bars if start <= _date(b.timestamp) <= end]
        for symbol, bars in raw.items()
    }
    params = MacroRegimeParams()
    spy = load_trend_by_day(data_dir / "klines" / "stocks" / "SPY" / "1d.csv", params.spy_window)
    uup = load_trend_by_day(data_dir / "klines" / "stocks" / "UUP" / "1d.csv", params.uup_window)
    strategy = MacroRegimePortfolioStrategy(TSMOM_SYMBOLS, spy, uup, params)
    config = Config(
        initial_cash=10_000.0, fee_rate=0.001, slippage=0.0005,
        max_weight=0.5, max_total_weight=1.0, rebalance_threshold=0.02,
    )
    result = run_backtest(series, strategy, config)
    metrics, _returns, _ = _metrics(result.equity)
    if abs((metrics.get("total_return") or 0) - 0.559212385603532) > 1e-6:
        raise RuntimeError(f"Macro baseline no coincide: {metrics.get('total_return')}")
    return metrics, daily_returns_from_equity(result.timeline, result.equity)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Cartera equal-weight de sleeves supervivientes (P10.22).")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    tsmom_metrics, tsmom_returns = load_tsmom(data_dir)
    carry_metrics, carry_returns = load_carry(data_dir)
    macro_metrics, macro_returns = load_macro(data_dir)
    returns_by_sleeve = {"tsmom_combined": tsmom_returns, "carry_11": carry_returns, "macro_p10_15": macro_returns}
    combined = combine_equal_monthly(returns_by_sleeve)
    combined_cost = combine_equal_monthly(returns_by_sleeve, rebalance_cost=0.0005)
    metrics, returns, sr = _metrics(combined["equity"])
    metrics_cost, _, _ = _metrics(combined_cost["equity"])
    dates = combined["dates"]

    sleeve_summary = {}
    for name, mapping in returns_by_sleeve.items():
        series = [mapping[d] for d in dates]
        equity = [1.0]
        for value in series:
            equity.append(equity[-1] * (1.0 + value))
        m, r, s = _metrics(equity)
        sleeve_summary[name] = {
            "metrics": m,
            "sharpe_per_period": s,
            "returns": r,
        }
    correlations = {}
    names = list(returns_by_sleeve)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            correlations[f"{a}~{b}"] = correlation(
                [returns_by_sleeve[a][d] for d in dates],
                [returns_by_sleeve[b][d] for d in dates],
            )

    family = trial_stats(ROOT / "research" / "trials.jsonl", family=FAMILY)
    n_trials = family["n"] + 1
    dsr = deflated_sharpe(
        sr, len(returns), skewness(returns), kurtosis(returns),
        trials=max(n_trials, 1), trial_sr_variance=family["sharpe_variance"],
    )
    passed_base = (
        (metrics.get("total_return") or -1) > 0
        and (metrics.get("sharpe") or 0) >= 1.0
        and (metrics.get("max_drawdown") or 1) < 0.15
        and dsr["dsr"] >= 0.95
    )
    verdict = args.verdict or ("candidate" if passed_base else "reject")
    payload = {
        "family": FAMILY,
        "symbols": ["tsmom_combined", "carry_11", "macro_p10_15"],
        "start": dates[0].isoformat() if dates else None,
        "end": dates[-1].isoformat() if dates else None,
        "days": len(dates),
        "weights": combined["weights"],
        "rebalance_events": combined["rebalance_events"],
        "portfolio": {
            "metrics": metrics,
            "sharpe_per_period": sr,
            "dsr": dsr,
            "trades": None,
        },
        "portfolio_with_5bps_rebalance_cost": {
            "metrics": metrics_cost,
            "sharpe_per_period": sharpe_per_period(returns_from_equity(combined_cost["equity"])) or 0.0,
        },
        "sleeves": {name: {"metrics": row["metrics"], "sharpe_per_period": row["sharpe_per_period"]} for name, row in sleeve_summary.items()},
        "correlations": correlations,
        "family_prior_n": family["n"],
        "family_trials_total": n_trials,
        "passed_base": passed_base,
        "verdict": verdict,
        "full_window_validation": {
            "tsmom_full": tsmom_metrics,
            "carry_full": carry_metrics,
            "macro_full": macro_metrics,
        },
    }
    if args.record:
        trial = record_trial(
            hypothesis=(
                "P10.22: equal-weight monthly portfolio of three surviving sleeves "
                "(TSMOM combined, carry 11, macro P10.15), common daily window"
            ),
            params={
                "strategy": "portfolio_equal_weight",
                "sleeves": ["tsmom_combined", "carry_11", "macro_p10_15"],
                "weights": combined["weights"],
                "rebalance_every": "month",
                "rebalance_cost": 0.0,
            },
            data={
                "source": "research_sleeves_equity_curves",
                "market": "multi",
                "interval": "1d",
                "symbols": ["tsmom_combined", "carry_11", "macro_p10_15"],
                "bars": len(dates),
                "start": dates[0].isoformat() if dates else None,
                "end": dates[-1].isoformat() if dates else None,
            },
            result={
                "sharpe_per_period": sr,
                "sharpe_annual": metrics.get("sharpe"),
                "max_drawdown": metrics.get("max_drawdown"),
                "total_return": metrics.get("total_return"),
                "dsr": dsr["dsr"],
                "n_obs": len(returns),
                "skew": skewness(returns),
                "kurt": kurtosis(returns),
                "volatility": metrics.get("annual_volatility"),
                "correlations": correlations,
            },
            verdict=verdict,
            notes=args.notes,
            family=FAMILY,
        )
        payload["trial_id"] = trial["id"]

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0
    print(
        f"Cartera 3 sleeves · {payload['start']} → {payload['end']} · {len(dates)} días comunes · "
        f"rebalanceos mensuales {combined['rebalance_events']}"
    )
    for name, row in sleeve_summary.items():
        m = row["metrics"]
        print(
            f"  {name:<15} ret {m['total_return']*100:+7.2f}% · Sharpe {m['sharpe']:5.2f} · "
            f"DD {m['max_drawdown']*100:5.2f}% · vol {m['annual_volatility']*100:5.2f}%"
        )
    m = metrics
    print(
        f"  {'PORTFOLIO':<15} ret {m['total_return']*100:+7.2f}% · Sharpe {m['sharpe']:5.2f} · "
        f"DD {m['max_drawdown']*100:5.2f}% · vol {m['annual_volatility']*100:5.2f}% · "
        f"DSR {dsr['dsr']:.3f} (N={n_trials}) · base={passed_base} → {verdict}"
    )
    mc = metrics_cost
    print(
        f"  portafolio 5bps: ret {mc['total_return']*100:+7.2f}% · Sharpe {mc['sharpe']:5.2f} · "
        f"DD {mc['max_drawdown']*100:5.2f}%"
    )
    for pair, value in correlations.items():
        print(f"  corr {pair}: {value:.3f}" if value is not None else f"  corr {pair}: n/a")
    if args.record:
        print("trial:", payload.get("trial_id"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
