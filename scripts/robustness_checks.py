#!/usr/bin/env python3
"""Offline robustness checks for the two paper candidates (2026-12-23).

Candidates:
* TSMOM combined (portfolio-vol overlay + extreme funding filter), 4 crypto
  symbols, 1d spot, 2020-09-22 -> 2026-12-20.
* Rebalanced funding carry, 11 USDT-M perpetuals, 2020-09-22 -> 2026-11-30.

This is diagnostic robustness, not a new strategy search: the pre-registered
parameters are kept fixed. Chronological blocks show regime stability with
causal warmup; cost and funding stress show margin of safety.

Usage:
    python scripts/robustness_checks.py
    python scripts/robustness_checks.py --json-out state/robustness.json --out research/reports/robustness-2026-12-23.md
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.carry import CarryBasisConfig, daily_funding, simulate_carry_basis  # noqa: E402
from research.data import load_funding, load_symbols  # noqa: E402
from research.engine import Config, run_backtest  # noqa: E402
from research.metrics import max_drawdown, performance, returns_from_equity  # noqa: E402
from research.strategies.tsmom_combined import TsmomOverlayFunding  # noqa: E402
from research.strategies.tsmom_filters import TsmomFundingParams  # noqa: E402
from research.strategies.tsmom_overlay import TsmomOverlayParams  # noqa: E402

TSMOM_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
CARRY_SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "BNBUSDT",
    "ADAUSDT",
    "BCHUSDT",
    "DOGEUSDT",
    "DOTUSDT",
    "LINKUSDT",
    "LTCUSDT",
    "XRPUSDT",
]
TSMOM_START = date(2020, 9, 22)
TSMOM_END = date(2026, 12, 20)
CARRY_START = date(2020, 9, 22)
CARRY_END = date(2026, 11, 30)


def _day(timestamp_ms: int) -> date:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).date()


def _filter_dates(series: dict[str, list], start: date, end: date) -> dict[str, list]:
    return {
        symbol: [bar for bar in bars if start <= _day(bar.timestamp) <= end]
        for symbol, bars in series.items()
    }


def _compact_metrics(metrics: dict) -> dict:
    return {
        "total_return": metrics.get("total_return"),
        "cagr": metrics.get("cagr"),
        "sharpe": metrics.get("sharpe"),
        "max_drawdown": metrics.get("max_drawdown"),
        "volatility": metrics.get("annual_volatility"),
    }


# ─── TSMOM COMBINED ───────────────────────────────────
def _tsmom_strategy(data_dir: Path, symbols: list[str]) -> TsmomOverlayFunding:
    funding = {
        symbol: load_funding(data_dir / "funding" / f"{symbol}.csv") for symbol in symbols
    }
    return TsmomOverlayFunding(
        symbols,
        overlay_params=TsmomOverlayParams(
            lookbacks=(20, 40, 80),
            vol_window=30,
            target_vol=0.10,
            periods_per_year=365.0,
            max_weight=0.5,
            max_total_weight=1.0,
        ),
        funding_by_symbol=funding,
        funding_params=TsmomFundingParams(
            threshold=0.0003,
            window_ms=86_400_000,
            exposure_multiplier=0.5,
        ),
    )


def tsmom_checks(data_dir: Path) -> dict:
    series = _filter_dates(
        load_symbols(data_dir, TSMOM_SYMBOLS, "1d", market="spot"),
        TSMOM_START,
        TSMOM_END,
    )
    strategy = _tsmom_strategy(data_dir, TSMOM_SYMBOLS)
    base_config = Config(
        initial_cash=10_000.0,
        fee_rate=0.001,
        slippage=0.0005,
        max_weight=0.5,
        max_total_weight=1.0,
        rebalance_threshold=0.02,
    )
    base = run_backtest(series, strategy, base_config)
    base_metrics = performance(base.equity, 365.0)

    cost_stress = {}
    for label, mult in (("x2", 2.0), ("x3", 3.0)):
        cfg = replace(
            base_config,
            fee_rate=base_config.fee_rate * mult,
            slippage=base_config.slippage * mult,
        )
        result = run_backtest(series, strategy, cfg)
        cost_stress[label] = {
            **_compact_metrics(performance(result.equity, 365.0)),
            "fee_rate": cfg.fee_rate,
            "slippage": cfg.slippage,
        }

    # Chronological blocks (fixed strategy with causal warmup; not a parameter refit).
    blocks = []
    equity = base.equity
    timeline = base.timeline
    by_year: dict[int, list[int]] = {}
    for index, timestamp in enumerate(timeline):
        by_year.setdefault(_day(timestamp).year, []).append(index)
    for year in sorted(by_year):
        indices = by_year[year]
        i0, i1 = indices[0], indices[-1]
        start_index = max(0, i0 - 1)
        segment = equity[start_index : i1 + 1]
        returns = returns_from_equity(segment)
        # Annualized Sharpe from daily returns in the block (performance on slice).
        slice_metrics = performance(segment, 365.0)
        blocks.append(
            {
                "period": str(year),
                "bars": i1 - i0 + 1,
                "total_return": segment[-1] / segment[0] - 1 if segment[0] else 0.0,
                "sharpe": slice_metrics.get("sharpe"),
                "max_drawdown": max_drawdown(segment),
            }
        )
    # Trades per block without O(n^2): map timestamps to year.
    year_of_ts = {timestamp: _day(timestamp).year for timestamp in timeline}
    for block in blocks:
        year = int(block["period"])
        block["trades"] = sum(1 for trade in base.trades if year_of_ts.get(trade.timestamp) == year)
        block.pop("bars", None)

    return {
        "symbols": TSMOM_SYMBOLS,
        "range": [TSMOM_START.isoformat(), TSMOM_END.isoformat()],
        "base": _compact_metrics(base_metrics),
        "trades": len(base.trades),
        "cost_stress": cost_stress,
        "yearly_blocks": blocks,
    }


# ─── CARRY 11 ─────────────────────────────────────────
def _baseline_carry_config(start: date = CARRY_START, end: date = CARRY_END) -> CarryBasisConfig:
    return CarryBasisConfig(
        symbols=tuple(CARRY_SYMBOLS),
        start=start,
        end=end,
        target_notional_pct=0.80 / len(CARRY_SYMBOLS),
        rebalance=True,
        rebalance_band=0.05,
    )


def _carry_metrics(result: dict) -> dict:
    metrics = result["metrics"]
    return {
        "total_return": metrics.get("total_return"),
        "cagr": metrics.get("cagr"),
        "sharpe": metrics.get("sharpe"),
        "max_drawdown": metrics.get("max_drawdown"),
        "volatility": metrics.get("annual_volatility"),
        "funding_total_usd": result.get("funding_total_usd"),
        "rebalance_trades": result.get("rebalance_trades"),
        "rebalance_fees": result.get("rebalance_fees"),
        "min_margin_ratio": result.get("min_margin_ratio"),
        "margin_call_days": result.get("margin_call_days"),
        "funding_positive_day_rate": result.get("funding_positive_day_rate"),
    }


def carry_checks(data_dir: Path) -> dict:
    spot = load_symbols(data_dir, CARRY_SYMBOLS, "1d", market="spot")
    perp = load_symbols(data_dir, CARRY_SYMBOLS, "1d", market="futures")
    funding = daily_funding(data_dir / "funding", CARRY_SYMBOLS)
    base_config = _baseline_carry_config()
    base = simulate_carry_basis(spot, perp, funding, base_config)

    # Subperiod blocks (each starts fresh; fixed rules).
    blocks = []
    ranges = (
        (date(2020, 9, 22), date(2022, 9, 21)),
        (date(2022, 9, 22), date(2024, 9, 21)),
        (date(2024, 9, 22), date(2026, 11, 30)),
    )
    for start, end in ranges:
        result = simulate_carry_basis(spot, perp, funding, _baseline_carry_config(start, end))
        blocks.append({"start": start.isoformat(), "end": end.isoformat(), **_carry_metrics(result)})

    # Cost stress (x2 and x3 fees/slippage, same funding).
    cost_stress = {}
    for label, mult in (("x2", 2.0), ("x3", 3.0)):
        cfg = replace(
            base_config,
            spot_fee=base_config.spot_fee * mult,
            spot_slippage=base_config.spot_slippage * mult,
            perp_fee=base_config.perp_fee * mult,
            perp_slippage=base_config.perp_slippage * mult,
        )
        result = simulate_carry_basis(spot, perp, funding, cfg)
        cost_stress[label] = _carry_metrics(result)

    # Funding stress: cut positive funding by 50% and 75% (keep negative payments).
    funding_stress = {}
    for label, positive_scale in (("pos_x0.5", 0.5), ("pos_x0.25", 0.25)):
        stressed = {
            symbol: {
                day: (rate * positive_scale if rate > 0 else rate)
                for day, rate in rates.items()
            }
            for symbol, rates in funding.items()
        }
        result = simulate_carry_basis(spot, perp, stressed, base_config)
        funding_stress[label] = _carry_metrics(result)

    # Start-date sensitivity (is the result an artifact of the exact launch date?).
    start_sensitivity = []
    for start in (
        date(2020, 10, 15),
        date(2020, 11, 15),
        date(2021, 1, 1),
        date(2021, 3, 1),
    ):
        result = simulate_carry_basis(spot, perp, funding, _baseline_carry_config(start, CARRY_END))
        start_sensitivity.append({"start": start.isoformat(), **_carry_metrics(result)})

    return {
        "symbols": CARRY_SYMBOLS,
        "range": [CARRY_START.isoformat(), CARRY_END.isoformat()],
        "base": _carry_metrics(base),
        "blocks": blocks,
        "cost_stress": cost_stress,
        "funding_stress": funding_stress,
        "start_sensitivity": start_sensitivity,
    }


def _pct(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value * 100:+.{digits}f}%"


def _num(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def render_markdown(tsmom: dict, carry: dict) -> str:
    lines = [
        "# Robustez offline de candidatos — 2026-12-23",
        "",
        "Diagnóstico de robustez (no es nueva búsqueda de parámetros; las reglas",
        "pre-registradas quedan fijas). Los bloques cronológicos usan warmup causal",
        "con la regla congelada; no son OOS puro porque los parámetros se fijaron",
        "mirando 2020-2026, pero muestran estabilidad entre regímenes. Todos los",
        "datos son históricos locales; sin red.",
        "",
        "## TSMOM combinado (overlay de cartera + filtro de funding) — 4 símbolos 1d",
        "",
        f"Rango {tsmom['range'][0]} → {tsmom['range'][1]}; configuración pre-registrada.",
        "",
        "| Prueba | Retorno total | Sharpe | Max DD | Vol anual |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    b = tsmom["base"]
    lines.append(
        f"| Base (fee 0.10% + slip 0.05%) | {_pct(b['total_return'])} | {_num(b['sharpe'])} | {_pct(b['max_drawdown'])} | {_pct(b['volatility'])} |"
    )
    for label, row in tsmom["cost_stress"].items():
        lines.append(
            f"| Costos {label} (fee {row['fee_rate']*100:.1f}% + slip {row['slippage']*100:.2f}%) | "
            f"{_pct(row['total_return'])} | {_num(row['sharpe'])} | {_pct(row['max_drawdown'])} | {_pct(row['volatility'])} |"
        )
    lines += [
        "",
        f"Trades totales: {tsmom['trades']}. Bloques por año (misma regla, warmup causal):",
        "",
        "| Año | Retorno | Sharpe | Max DD | Trades |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for block in tsmom["yearly_blocks"]:
        lines.append(
            f"| {block['period']} | {_pct(block['total_return'])} | {_num(block['sharpe'])} | "
            f"{_pct(block['max_drawdown'])} | {block['trades']} |"
        )
    lines += [
        "",
        "## Carry rebalanceado 11 perpetuos (gross 80%/11 por símbolo)",
        "",
        f"Rango {carry['range'][0]} → {carry['range'][1]}; configuración P8.7 (rebalanceo diario, banda 5%).",
        "",
        "| Prueba | Retorno total | Sharpe | Max DD | Vol anual | Margin calls | Margen mín |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    c = carry["base"]
    lines.append(
        f"| Base | {_pct(c['total_return'])} | {_num(c['sharpe'])} | {_pct(c['max_drawdown'])} | "
        f"{_pct(c['volatility'])} | {c['margin_call_days']} | {_num(c['min_margin_ratio'], 3)} |"
    )
    for label, row in carry["cost_stress"].items():
        lines.append(
            f"| Costos {label} | {_pct(row['total_return'])} | {_num(row['sharpe'])} | {_pct(row['max_drawdown'])} | "
            f"{_pct(row['volatility'])} | {row['margin_call_days']} | {_num(row['min_margin_ratio'], 3)} |"
        )
    for label, row in carry["funding_stress"].items():
        lines.append(
            f"| Funding {label} | {_pct(row['total_return'])} | {_num(row['sharpe'])} | {_pct(row['max_drawdown'])} | "
            f"{_pct(row['volatility'])} | {row['margin_call_days']} | {_num(row['min_margin_ratio'], 3)} |"
        )
    lines += [
        "",
        "Bloques cronológicos (cada uno arranca plano con la misma regla):",
        "",
        "| Bloque | Retorno | Sharpe | Max DD | Vol anual | Funding USD | Margin calls |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for block in carry["blocks"]:
        lines.append(
            f"| {block['start']} → {block['end']} | {_pct(block['total_return'])} | {_num(block['sharpe'])} | "
            f"{_pct(block['max_drawdown'])} | {_pct(block['volatility'])} | ${block['funding_total_usd']:,.0f} | {block['margin_call_days']} |"
        )
    lines += [
        "",
        "Sensibilidad a la fecha de inicio (mismo fin 2026-11-30):",
        "",
        "| Inicio | Retorno | Sharpe | Max DD | Vol anual | Margin calls |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in carry["start_sensitivity"]:
        lines.append(
            f"| {row['start']} | {_pct(row['total_return'])} | {_num(row['sharpe'])} | {_pct(row['max_drawdown'])} | "
            f"{_pct(row['volatility'])} | {row['margin_call_days']} |"
        )
    lines += [
        "",
        "## Lectura",
        "",
        "- Las pruebas son diagnósticas: no cambian fichas ni veredictos; sirven",
        "  para dimensionar el riesgo del primer capital real.",
        "- TSMOM combinado: chequear consistencia de Sharpe entre años y cuánto",
        "  cae con costos x2/x3 (estrategia de baja frecuencia; el retorno es menor",
        "  que BTC pero con DD mucho más bajo).",
        "- Carry 11: chequear que Sharpe siga positivo con costos x2/x3 y con",
        "  funding positivo recortado 50-75%, que no haya margin calls y que la",
        "  sensibilidad a la fecha de inicio no sea un artefacto de un solo período.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chequeos de robustez offline de los candidatos.")
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    data_dir = Path(args.data)
    tsmom = tsmom_checks(data_dir)
    carry = carry_checks(data_dir)
    payload = {"tsmom_combined": tsmom, "carry_11": carry}
    if args.json_out:
        target = Path(args.json_out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    report = render_markdown(tsmom, carry)
    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(report, encoding="utf-8")
        print(f"reporte escrito en {target}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
