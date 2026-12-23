#!/usr/bin/env python3
"""Run a parameter grid over the historical store with PBO and DSR reporting.

Usage:
    python scripts/research_sweep.py --symbols BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT \
        --interval 1d --strategy tsmom \
        --param "lookbacks=10,20,40|20,40,80" --param vol_target=0.1,0.2 \
        --out research/reports/sweep.md

The sweep core is deterministic and offline; this CLI only loads local CSVs via
``research.data.load_symbols``. Nothing is recorded in ``research/trials.jsonl``
unless ``--record`` is passed (use ``--trials-path`` to redirect it).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS_DIR))

import research_backtest as backtest_cli  # noqa: E402
from research.data import load_symbols  # noqa: E402
from research.metrics import kurtosis, skewness  # noqa: E402
from research.sweep import (  # noqa: E402
    SWEEP_PARAM_KEYS,
    config_label,
    expand_grid,
    parse_grid_json,
    parse_param_specs,
    render_sweep_markdown,
    run_sweep,
)
from research.trials import infer_family, record_trial  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Parameter sweep con PBO (CSCV) y Deflated Sharpe."
    )
    backtest_cli.add_data_arguments(parser)
    backtest_cli.add_strategy_arguments(parser)
    backtest_cli.add_output_arguments(parser)
    parser.set_defaults(strategy="tsmom", interval="1d")
    parser.add_argument(
        "--param",
        action="append",
        default=[],
        metavar="KEY=V1,V2,...",
        help="grilla de un parámetro; usar | para alternativas con comas, ej. lookbacks=20,40|40,80",
    )
    parser.add_argument(
        "--grid-json",
        default=None,
        metavar="JSON|PATH",
        help="objeto JSON {param: [valores]} inline o ruta a un archivo",
    )
    parser.add_argument("--blocks", type=int, default=8, help="bloques CSCV para PBO (par)")
    parser.add_argument("--out", default=None, help="ruta del reporte Markdown")
    return parser


def _unique_label(label: str, seen: dict[str, int]) -> str:
    count = seen.get(label, 0) + 1
    seen[label] = count
    return label if count == 1 else f"{label} #{count}"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass

    args = build_parser().parse_args(argv)
    symbols = [symbol.strip().upper() for symbol in args.symbols.split(",") if symbol.strip()]
    if not symbols:
        print("error: --symbols no puede estar vacío", file=sys.stderr)
        return 2

    try:
        grid = {}
        if args.grid_json:
            grid.update(parse_grid_json(args.grid_json))
        if args.param:
            grid.update(parse_param_specs(args.param))
        unknown = sorted(set(grid) - SWEEP_PARAM_KEYS)
        if unknown:
            raise ValueError(f"parámetro desconocido: {', '.join(unknown)}")
        combinations = expand_grid(grid)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    try:
        series = load_symbols(args.data, symbols, args.interval)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    start_date = date.fromisoformat(args.start) if args.start else None
    end_date = date.fromisoformat(args.end) if args.end else None
    if start_date or end_date:
        series = backtest_cli.filter_series_by_date(series, start_date, end_date)
    if not series.get(symbols[0]):
        print(f"error: {symbols[0]} no tiene barras en el rango pedido", file=sys.stderr)
        return 1

    try:
        config = backtest_cli.build_config(args, symbols)
        base_vars = vars(args).copy()
        strategies = {}
        params_by_name: dict[str, dict] = {}
        seen_labels: dict[str, int] = {}
        for combo in combinations:
            label = _unique_label(config_label(combo), seen_labels)
            cfg_args = argparse.Namespace(**{**base_vars, **combo})
            strategies[label] = backtest_cli.build_strategy(args.strategy, symbols, cfg_args)
            params_by_name[label] = combo
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    periods = backtest_cli.PERIODS_PER_YEAR[args.interval]
    trial_path = Path(args.trials_path) if args.trials_path else None
    sweep_family = args.family or infer_family(
        args.strategy, interval=args.interval, market=args.market
    )
    try:
        sweep_result = run_sweep(
            series,
            strategies,
            config=config,
            periods_per_year=periods,
            blocks=args.blocks,
            trial_path=trial_path,
            params_by_name=params_by_name,
            family=sweep_family,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    data_start = datetime.fromtimestamp(
        sweep_result["start_timestamp"] / 1000, tz=timezone.utc
    ).date().isoformat()
    data_end = datetime.fromtimestamp(
        sweep_result["end_timestamp"] / 1000, tz=timezone.utc
    ).date().isoformat()

    if args.record:
        for entry in sweep_result["configs"]:
            name = entry["name"]
            returns = sweep_result["returns"][name]
            record_trial(
                hypothesis=(
                    f"sweep {args.strategy} on {','.join(symbols)} {args.interval} [{name}]"
                ),
                params={
                    "strategy": args.strategy,
                    "fee": args.fee,
                    "slippage": args.slippage,
                    **entry["params"],
                },
                data={
                    "source": {
                        "spot": "binance_vision",
                        "futures": "binance_vision_um",
                        "stocks": "yahoo_finance",
                    }.get(args.market, args.market),
                    "market": args.market,
                    "symbols": symbols,
                    "interval": args.interval,
                    "bars": sweep_result["bars"],
                    "start": data_start,
                    "end": data_end,
                },
                result={
                    "sharpe_per_period": entry["sharpe_per_period"] or 0.0,
                    "sharpe_annual": entry["metrics"].get("sharpe"),
                    "max_drawdown": entry["metrics"].get("max_drawdown"),
                    "total_return": entry["metrics"].get("total_return"),
                    "dsr": entry["deflated_sharpe"]["dsr"],
                    "n_obs": len(returns),
                    "skew": skewness(returns),
                    "kurt": kurtosis(returns),
                },
                verdict=args.verdict,
                notes=args.notes,
                path=trial_path,
                family=sweep_family,
            )

    if args.out:
        report = render_sweep_markdown(
            sweep_result,
            strategy=args.strategy,
            symbols=symbols,
            interval=args.interval,
        )
        try:
            target = Path(args.out)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(report, encoding="utf-8")
        except OSError as exc:
            print(f"error: no se pudo escribir el reporte: {exc}", file=sys.stderr)
            return 1

    payload = {
        "strategy": args.strategy,
        "symbols": symbols,
        "interval": args.interval,
        "family": sweep_family,
        **sweep_result,
    }

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    print(
        f"sweep {args.strategy} · {', '.join(symbols)} · {args.interval} · "
        f"{sweep_result['bars']} barras · {len(sweep_result['configs'])} configs"
    )
    for entry in sweep_result["configs"]:
        metrics = entry["metrics"]
        sharpe = metrics.get("sharpe")
        sharpe_text = "n/a" if sharpe is None else f"{sharpe:.2f}"
        dsr = entry["deflated_sharpe"]["dsr"]
        print(
            f"  {entry['name']:<44} ret {metrics['total_return'] * 100:+7.2f}% · "
            f"Sharpe {sharpe_text} · maxDD {metrics['max_drawdown'] * 100:6.2f}% · "
            f"trades {entry['trades']} · DSR {dsr:.3f}"
        )
    pbo_result = sweep_result["pbo"]
    if pbo_result:
        print(
            f"  PBO (CSCV)         {pbo_result['pbo']:.3f}  "
            f"({pbo_result['combinations']} combos, {pbo_result['blocks']} bloques)"
        )
    else:
        print("  PBO (CSCV)         n/a (configs/retornos insuficientes)")
    accounting = sweep_result["trial_accounting"]
    print(
        f"  DSR trials         N={accounting['total_trials']} "
        f"(registry {accounting['registry_trials']} + sweep {accounting['sweep_configs']}) · "
        f"var Sharpe {accounting['sharpe_variance']:.6g}"
    )
    if sweep_result["best"]:
        print(f"  mejor Sharpe       {sweep_result['best']}")
    if args.out:
        print(f"  reporte            {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
