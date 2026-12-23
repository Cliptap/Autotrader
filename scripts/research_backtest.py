#!/usr/bin/env python3
"""Run a strategy on the historical store with the v2 evaluation engine.

Usage:
    python scripts/research_backtest.py --symbols BTCUSDT --interval 1h --strategy buyhold
    python scripts/research_backtest.py --symbols BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT --interval 1d --strategy buyhold --json
    python scripts/research_backtest.py --symbols BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT --interval 1d --strategy tsmom --equity-csv state/equity.csv --equity-png state/equity.png
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.data import load_fng, load_funding, load_symbols  # noqa: E402
from research.engine import Bar, Config, History, buy_and_hold, run_backtest  # noqa: E402
from research.metrics import (  # noqa: E402
    classify_trend,
    deflated_sharpe,
    kurtosis,
    performance,
    regime_breakdown,
    returns_from_equity,
    sharpe_per_period,
    skewness,
)
from research.reporting import write_equity_csv, write_equity_png  # noqa: E402
from research.trials import infer_family, record_trial, trial_stats  # noqa: E402

PERIODS_PER_YEAR = {"5m": 105_120.0, "1h": 8760.0, "1d": 365.0}


def equal_weight(symbols: list[str]):
    weight = 1.0 / len(symbols)

    def strategy(history: History) -> dict[str, float]:
        return {symbol: weight for symbol in symbols}

    return strategy


def default_lookbacks(interval: str, strategy: str = "tsmom") -> tuple[int, ...]:
    if strategy == "mop":
        return (63, 126, 252)
    if strategy == "csmom":
        return (20, 40, 80)
    if interval == "5m":
        return (288, 576, 1152)
    return (168, 336, 672) if interval == "1h" else (20, 40, 80)


def default_vol_window(interval: str) -> int:
    if interval == "5m":
        return 288
    return 168 if interval == "1h" else 30


def parse_lookbacks(value, default: tuple[int, ...]) -> tuple[int, ...]:
    if value is None:
        return default
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("(") and text.endswith(")"):
            text = text[1:-1]
        return tuple(int(item.strip()) for item in text.split(",") if item.strip())
    return tuple(int(item) for item in value)


def build_strategy(name: str, symbols: list[str], args: argparse.Namespace):
    if name == "buyhold":
        return equal_weight(symbols) if len(symbols) > 1 else buy_and_hold(symbols[0])
    if name == "tsmom":
        from research.strategies.tsmom import Tsmom, TsmomParams

        lookbacks = parse_lookbacks(
            getattr(args, "lookbacks", None), default_lookbacks(args.interval)
        )
        vol_window = getattr(args, "vol_window", None) or default_vol_window(args.interval)
        return Tsmom(
            symbols,
            TsmomParams(
                lookbacks=lookbacks,
                vol_window=vol_window,
                vol_target=args.vol_target,
                periods_per_year=PERIODS_PER_YEAR[args.interval],
                max_weight=args.max_weight,
                long_short=args.long_short,
            ),
        )
    if name in ("tsmom_fng", "tsmom_funding", "tsmom_overlay", "tsmom_overlay_funding"):
        from research.strategies.tsmom import TsmomParams

        lookbacks = parse_lookbacks(
            getattr(args, "lookbacks", None), default_lookbacks(args.interval)
        )
        vol_window = getattr(args, "vol_window", None) or default_vol_window(args.interval)
        base_params = TsmomParams(
            lookbacks=lookbacks,
            vol_window=vol_window,
            vol_target=args.vol_target,
            periods_per_year=PERIODS_PER_YEAR[args.interval],
            max_weight=args.max_weight,
        )
        if name == "tsmom_fng":
            from research.strategies.tsmom_filters import TsmomFngFilter, TsmomFngParams

            rows = load_fng(args.fng_file)
            return TsmomFngFilter(
                symbols,
                base_params=base_params,
                fng_rows=rows,
                params=TsmomFngParams(
                    greed_classification=args.fng_class,
                    exposure_multiplier=args.fng_multiplier,
                ),
            )
        if name == "tsmom_funding":
            from research.strategies.tsmom_filters import TsmomFundingFilter, TsmomFundingParams

            funding_by_symbol = {
                symbol: load_funding(Path(args.data) / "funding" / f"{symbol}.csv")
                for symbol in symbols
            }
            return TsmomFundingFilter(
                symbols,
                base_params=base_params,
                funding_by_symbol=funding_by_symbol,
                params=TsmomFundingParams(
                    threshold=args.funding_threshold,
                    exposure_multiplier=args.funding_multiplier,
                ),
            )
        if name == "tsmom_overlay_funding":
            from research.strategies.tsmom_combined import TsmomOverlayFunding
            from research.strategies.tsmom_filters import TsmomFundingParams
            from research.strategies.tsmom_overlay import TsmomOverlayParams

            funding_by_symbol = {
                symbol: load_funding(Path(args.data) / "funding" / f"{symbol}.csv")
                for symbol in symbols
            }
            return TsmomOverlayFunding(
                symbols,
                overlay_params=TsmomOverlayParams(
                    lookbacks=lookbacks,
                    vol_window=vol_window,
                    target_vol=args.vol_target,
                    periods_per_year=PERIODS_PER_YEAR[args.interval],
                    max_weight=args.max_weight,
                    max_total_weight=args.max_total_weight,
                ),
                funding_by_symbol=funding_by_symbol,
                funding_params=TsmomFundingParams(
                    threshold=args.funding_threshold,
                    exposure_multiplier=args.funding_multiplier,
                ),
            )
        from research.strategies.tsmom_overlay import TsmomOverlayParams, TsmomPortfolioOverlay

        return TsmomPortfolioOverlay(
            symbols,
            TsmomOverlayParams(
                lookbacks=lookbacks,
                vol_window=vol_window,
                target_vol=args.vol_target,
                periods_per_year=PERIODS_PER_YEAR[args.interval],
                max_weight=args.max_weight,
                max_total_weight=args.max_total_weight,
            ),
        )
    if name == "meanrev":
        from research.strategies.mean_reversion import MeanReversion, MeanReversionParams

        target_pct = args.mr_target if args.mr_target is not None else 2.0 * args.mr_stop
        return MeanReversion(
            symbols,
            MeanReversionParams(
                window=args.mr_window,
                entry_z=args.mr_entry_z,
                exit_z=args.mr_exit_z,
                stop_pct=args.mr_stop,
                target_pct=target_pct,
                max_hold_bars=args.max_hold,
                max_weight=args.max_weight,
            ),
        )
    if name == "csmom":
        from research.strategies.csmom import Csmom, CsmomParams

        lookbacks = parse_lookbacks(
            getattr(args, "lookbacks", None), default_lookbacks(args.interval, name)
        )
        vol_window = getattr(args, "vol_window", None) or default_vol_window(args.interval)
        return Csmom(
            symbols,
            CsmomParams(
                lookbacks=lookbacks,
                top_k=args.top_k,
                vol_window=vol_window,
                vol_target=args.vol_target,
                periods_per_year=PERIODS_PER_YEAR[args.interval],
                max_weight=args.max_weight,
                max_total_weight=args.max_total_weight,
                long_short=args.long_short,
            ),
        )
    if name == "mop":
        from research.strategies.mop import Mop, MopParams

        lookbacks = parse_lookbacks(
            getattr(args, "lookbacks", None), default_lookbacks(args.interval, name)
        )
        vol_window = getattr(args, "vol_window", None) or default_vol_window(args.interval)
        return Mop(
            symbols,
            MopParams(
                lookbacks=lookbacks,
                vol_window=vol_window,
                vol_target=args.vol_target,
                periods_per_year=PERIODS_PER_YEAR[args.interval],
                max_weight=args.max_weight,
            ),
        )
    if name == "stablecoin_flow":
        from research.data import load_onchain_series
        from research.strategies.stablecoin_flow import StablecoinFlow, StablecoinFlowParams

        supply = load_onchain_series(getattr(args, "stablecoin_file"))
        return StablecoinFlow(
            symbols,
            supply,
            StablecoinFlowParams(
                vol_target=args.vol_target,
                periods_per_year=PERIODS_PER_YEAR[args.interval],
                max_weight=args.max_weight,
            ),
        )
    raise SystemExit(f"estrategia desconocida: {name}")


def filter_bars_by_date(
    bars: Sequence[Bar], start_date: date | None, end_date: date | None
) -> list[Bar]:
    if not start_date and not end_date:
        return list(bars)
    selected: list[Bar] = []
    for bar in bars:
        day = datetime.fromtimestamp(bar.timestamp / 1000, tz=timezone.utc).date()
        if start_date and day < start_date:
            continue
        if end_date and day > end_date:
            continue
        selected.append(bar)
    return selected


def filter_series_by_date(
    series: dict[str, list[Bar]], start_date: date | None, end_date: date | None
) -> dict[str, list[Bar]]:
    return {
        symbol: filter_bars_by_date(bars, start_date, end_date)
        for symbol, bars in series.items()
    }


def build_config(args: argparse.Namespace, symbols: list[str]) -> Config:
    funding: dict[str, dict[int, float]] = {}
    if args.funding:
        for symbol in symbols:
            rates = load_funding(Path(args.data) / "funding" / f"{symbol}.csv")
            if rates:
                funding[symbol] = rates
    return Config(
        initial_cash=args.cash,
        fee_rate=args.fee,
        slippage=args.slippage,
        funding=funding,
        max_weight=args.max_weight,
        max_total_weight=args.max_total_weight,
        rebalance_threshold=args.rebalance_threshold,
        allow_short=args.allow_short,
        rebalance_every=args.rebalance_every,
    )


def benchmark_config_from(config: Config) -> Config:
    """Same cash/costs as the strategy, but fully invested buy-and-hold."""
    return Config(
        initial_cash=config.initial_cash,
        fee_rate=config.fee_rate,
        slippage=config.slippage,
        max_weight=1.0,
        max_total_weight=1.0,
        rebalance_threshold=config.rebalance_threshold,
        allow_short=config.allow_short,
        rebalance_every=config.rebalance_every,
        fee_rates=dict(config.fee_rates),
        funding=config.funding,
    )


def run_benchmark(
    bars: Sequence[Bar],
    symbol: str,
    timeline: Sequence[int],
    config: Config,
    periods_per_year: float,
    strategy_metrics: dict,
) -> tuple[list[float], dict] | None:
    """Run buy-and-hold on the strategy's exact timeline; None if impossible."""
    timeline_set = set(timeline)
    aligned_bars = [bar for bar in bars if bar.timestamp in timeline_set]
    if len(aligned_bars) < 2:
        return None
    result = run_backtest(
        {symbol: aligned_bars}, buy_and_hold(symbol), benchmark_config_from(config)
    )
    if list(result.timeline) != list(timeline):
        return None
    metrics = performance(result.equity, periods_per_year)
    strategy_total = strategy_metrics.get("total_return")
    benchmark_total = metrics.get("total_return")
    strategy_sharpe = strategy_metrics.get("sharpe")
    benchmark_sharpe = metrics.get("sharpe")
    payload = {
        "symbol": symbol,
        "metrics": metrics,
        "total_return": benchmark_total,
        "sharpe": benchmark_sharpe,
        "max_drawdown": metrics.get("max_drawdown"),
        "excess_return": (
            strategy_total - benchmark_total
            if strategy_total is not None and benchmark_total is not None
            else None
        ),
        "excess_sharpe": (
            strategy_sharpe - benchmark_sharpe
            if strategy_sharpe is not None and benchmark_sharpe is not None
            else None
        ),
    }
    return result.equity, payload


def add_data_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--symbols", default="BTCUSDT")
    parser.add_argument("--start", default=None, help="YYYY-MM-DD (filtra barras)")
    parser.add_argument("--end", default=None, help="YYYY-MM-DD (filtra barras)")
    parser.add_argument("--interval", choices=("5m", "1h", "1d"), default="1h")
    parser.add_argument("--market", choices=("spot", "futures", "stocks"), default="spot")


def add_strategy_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--strategy", default="buyhold")
    parser.add_argument("--cash", type=float, default=10_000.0)
    parser.add_argument("--fee", type=float, default=0.001, help="fee por lado (fracción)")
    parser.add_argument("--slippage", type=float, default=0.0005, help="slippage por lado (fracción)")
    parser.add_argument("--funding", action="store_true", help="aplicar funding de futuros si existe")
    parser.add_argument("--lookbacks", default=None, help="TSMOM: lookbacks separados por coma")
    parser.add_argument("--vol-window", type=int, default=None, help="TSMOM: ventana de volatilidad")
    parser.add_argument("--vol-target", type=float, default=0.30, help="TSMOM/CSMOM: volatilidad anual objetivo")
    parser.add_argument("--max-weight", type=float, default=0.5, help="peso máximo por activo")
    parser.add_argument("--max-total-weight", type=float, default=1.0, help="exposición total máxima")
    parser.add_argument("--allow-short", action="store_true", help="permitir posiciones cortas en el motor")
    parser.add_argument("--long-short", action="store_true", help="TSMOM long/short (emite señales cortas)")
    parser.add_argument(
        "--rebalance-every",
        choices=("bar", "month"),
        default="bar",
        help="frecuencia de rebalanceo: cada barra (default) o mensual (decisión fin de mes, ejecución apertura siguiente)",
    )
    parser.add_argument("--top-k", type=int, default=2, help="CSMOM: activos seleccionados")
    parser.add_argument("--fng-file", default=str(ROOT / "data" / "history" / "fng.csv"))
    parser.add_argument(
        "--stablecoin-file",
        default=str(ROOT / "data" / "history" / "onchain" / "stablecoin_supply.csv"),
        help="CSV de supply de stablecoins (timestamp ms, total_usd) para --strategy stablecoin_flow",
    )
    parser.add_argument("--fng-class", default="Extreme Greed")
    parser.add_argument("--fng-multiplier", type=float, default=0.5)
    parser.add_argument("--funding-threshold", type=float, default=0.0003)
    parser.add_argument("--funding-multiplier", type=float, default=0.5)
    parser.add_argument("--mr-window", type=int, default=48)
    parser.add_argument("--mr-entry-z", type=float, default=2.0)
    parser.add_argument("--mr-exit-z", type=float, default=0.0)
    parser.add_argument("--mr-stop", type=float, default=0.02)
    parser.add_argument("--mr-target", type=float, default=None, help="MEANREV: take profit (default: 2 x mr-stop)")
    parser.add_argument("--max-hold", type=int, default=48)
    parser.add_argument("--rebalance-threshold", type=float, default=0.02, help="banda muerta de rebalanceo (fracción del equity)")
    parser.add_argument("--regime-window", type=int, default=200)


def add_output_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--family",
        default=None,
        help="familia de búsqueda para el DSR (default: inferida de estrategia/mercado/intervalo)",
    )
    parser.add_argument("--record", action="store_true", help="registrar el trial")
    parser.add_argument("--verdict", default="pending")
    parser.add_argument("--notes", default="")
    parser.add_argument(
        "--trials-path",
        default=None,
        help="ruta alternativa al registro de trials (default: research/trials.jsonl)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Backtest v2 sobre el histórico local.")
    add_data_arguments(parser)
    add_strategy_arguments(parser)
    add_output_arguments(parser)
    parser.add_argument(
        "--benchmark",
        default="BTCUSDT",
        help="símbolo buy-and-hold de comparación (vacío para desactivar)",
    )
    parser.add_argument("--equity-csv", default=None, help="exportar curva de equity a CSV")
    parser.add_argument("--equity-png", default=None, help="exportar curva de equity a PNG")
    return parser


def _format_optional(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass

    args = build_parser().parse_args(argv)
    symbols = [symbol.strip().upper() for symbol in args.symbols.split(",") if symbol.strip()]
    try:
        series = load_symbols(args.data, symbols, args.interval, market=args.market)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    start_date = date.fromisoformat(args.start) if args.start else None
    end_date = date.fromisoformat(args.end) if args.end else None
    if start_date or end_date:
        series = filter_series_by_date(series, start_date, end_date)

    config = build_config(args, symbols)
    strategy = build_strategy(args.strategy, symbols, args)
    result = run_backtest(series, strategy, config)

    periods = PERIODS_PER_YEAR[args.interval]
    metrics = performance(result.equity, periods)
    returns = returns_from_equity(result.equity)
    sr = sharpe_per_period(returns) or 0.0
    trial_path = Path(args.trials_path) if args.trials_path else None
    trial_family = args.family or infer_family(
        args.strategy, interval=args.interval, market=args.market
    )
    stats = trial_stats(trial_path, family=trial_family)
    global_stats = trial_stats(trial_path)
    family_trials_total = stats["n"] + 1
    dsr = deflated_sharpe(
        sr,
        len(returns),
        skewness(returns),
        kurtosis(returns),
        trials=max(family_trials_total, 1),
        trial_sr_variance=stats["sharpe_variance"],
    )

    benchmark_symbol = args.benchmark.strip().upper() if args.benchmark else None
    benchmark_equity: list[float] | None = None
    benchmark_payload: dict | None = None
    if benchmark_symbol:
        bench_bars = series.get(benchmark_symbol)
        if bench_bars is None:
            try:
                loaded = load_symbols(args.data, [benchmark_symbol], args.interval, market=args.market)
                bench_bars = filter_bars_by_date(
                    loaded[benchmark_symbol], start_date, end_date
                )
            except (FileNotFoundError, ValueError, OSError) as exc:
                print(
                    f"warning: benchmark {benchmark_symbol} no disponible: {exc}",
                    file=sys.stderr,
                )
                bench_bars = None
        if bench_bars is not None:
            outcome = run_benchmark(
                bench_bars, benchmark_symbol, result.timeline, config, periods, metrics
            )
            if outcome is not None:
                benchmark_equity, benchmark_payload = outcome
            else:
                print(
                    f"warning: benchmark {benchmark_symbol} sin timeline compatible; "
                    "se omite la comparación",
                    file=sys.stderr,
                )

    try:
        if args.equity_csv:
            write_equity_csv(
                args.equity_csv,
                result.timeline,
                result.equity,
                benchmark_equity=benchmark_equity,
            )
        if args.equity_png:
            write_equity_png(
                args.equity_png,
                result.timeline,
                result.equity,
                benchmark_equity=benchmark_equity,
                benchmark_symbol=benchmark_symbol if benchmark_payload else None,
                title=f"{args.strategy} · {', '.join(symbols)} · {args.interval}",
            )
    except (OSError, ValueError) as exc:
        print(f"error: no se pudo exportar equity: {exc}", file=sys.stderr)
        return 1

    first_symbol = symbols[0]
    closes = [bar.close for bar in series[first_symbol]]
    labels = classify_trend(closes, window=args.regime_window)[1:]
    regimes = regime_breakdown(returns, labels, periods_per_year=periods)

    payload = {
        "strategy": args.strategy,
        "symbols": symbols,
        "interval": args.interval,
        "bars": len(result.timeline),
        "trades": len(result.trades),
        "metrics": metrics,
        "family": trial_family,
        "deflated_sharpe": dsr,
        "trials": family_trials_total,
        "dsr_accounting": {
            "family": trial_family,
            "family_trials_before": stats["n"],
            "family_trials_total": family_trials_total,
            "family_records": stats["records"],
            "family_sharpe_variance": stats["sharpe_variance"],
            "global_trials_before": global_stats["n"],
        },
        "regimes": regimes,
        "benchmark": benchmark_payload,
    }

    if args.record:
        data_start = datetime.fromtimestamp(min(result.timeline) / 1000, tz=timezone.utc).date().isoformat()
        data_end = datetime.fromtimestamp(max(result.timeline) / 1000, tz=timezone.utc).date().isoformat()
        trial_result = {
            "sharpe_per_period": sr,
            "sharpe_annual": metrics.get("sharpe"),
            "max_drawdown": metrics.get("max_drawdown"),
            "dsr": dsr["dsr"],
            "family": trial_family,
            "family_trials_total": family_trials_total,
            "family_sharpe_variance": stats["sharpe_variance"],
            "global_trials_before": global_stats["n"],
            "n_obs": len(returns),
            "skew": skewness(returns),
            "kurt": kurtosis(returns),
        }
        if benchmark_payload is not None:
            trial_result.update(
                {
                    "benchmark_symbol": benchmark_payload["symbol"],
                    "benchmark_total_return": benchmark_payload["total_return"],
                    "benchmark_sharpe_annual": benchmark_payload["sharpe"],
                    "excess_return": benchmark_payload["excess_return"],
                    "excess_sharpe": benchmark_payload["excess_sharpe"],
                }
            )
        record_trial(
            hypothesis=f"{args.strategy} on {','.join(symbols)} {args.interval}",
            params={
                "strategy": args.strategy,
                "fee": args.fee,
                "slippage": args.slippage,
                "lookbacks": args.lookbacks,
                "vol_window": args.vol_window,
                "vol_target": args.vol_target,
                "max_weight": args.max_weight,
                "max_total_weight": args.max_total_weight,
                "allow_short": args.allow_short,
                "long_short": args.long_short,
                "rebalance_every": args.rebalance_every,
                "top_k": args.top_k if args.strategy == "csmom" else None,
                "fng_class": args.fng_class if args.strategy == "tsmom_fng" else None,
                "fng_multiplier": args.fng_multiplier if args.strategy == "tsmom_fng" else None,
                "funding_threshold": args.funding_threshold
                if args.strategy in ("tsmom_funding", "tsmom_overlay_funding")
                else None,
                "funding_multiplier": args.funding_multiplier
                if args.strategy in ("tsmom_funding", "tsmom_overlay_funding")
                else None,
                "mr_window": args.mr_window if args.strategy == "meanrev" else None,
                "mr_entry_z": args.mr_entry_z if args.strategy == "meanrev" else None,
                "mr_exit_z": args.mr_exit_z if args.strategy == "meanrev" else None,
                "mr_stop": args.mr_stop if args.strategy == "meanrev" else None,
                "mr_target": (
                    args.mr_target if args.mr_target is not None else 2.0 * args.mr_stop
                )
                if args.strategy == "meanrev"
                else None,
                "max_hold": args.max_hold if args.strategy == "meanrev" else None,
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
                "bars": len(result.timeline),
                "start": data_start,
                "end": data_end,
            },
            result=trial_result,
            verdict=args.verdict,
            notes=args.notes,
            path=trial_path,
            family=trial_family,
        )

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    print(f"{args.strategy} · {', '.join(symbols)} · {args.interval} · {len(result.timeline)} barras")
    print(f"  retorno total      {metrics['total_return'] * 100:+.2f}%")
    if metrics.get("cagr") is not None:
        print(f"  CAGR               {metrics['cagr'] * 100:+.2f}%")
    print(f"  volatilidad anual  {metrics['annual_volatility'] * 100:.2f}%")
    print(f"  Sharpe             {metrics['sharpe'] if metrics['sharpe'] is None else round(metrics['sharpe'], 2)}")
    print(f"  max drawdown       {metrics['max_drawdown'] * 100:.2f}%")
    print(f"  trades             {len(result.trades)}")
    print(
        f"  DSR familia {trial_family} (N={family_trials_total}, global N={global_stats['n']}) "
        f"{dsr['dsr']:.3f}  (SR0 {dsr['sr0']:.4f} por período)"
    )
    if benchmark_payload is not None:
        bench_metrics = benchmark_payload["metrics"]
        print(
            f"  benchmark {benchmark_payload['symbol']:<8} retorno total "
            f"{bench_metrics['total_return'] * 100:+.2f}%"
        )
        print(
            f"  benchmark          Sharpe {_format_optional(bench_metrics.get('sharpe'))} · "
            f"max DD {bench_metrics['max_drawdown'] * 100:.2f}%"
        )
        if benchmark_payload["excess_return"] is not None:
            print(
                f"  exceso vs benchmark retorno "
                f"{benchmark_payload['excess_return'] * 100:+.2f}%"
            )
        if benchmark_payload["excess_sharpe"] is not None:
            print(
                f"  exceso vs benchmark Sharpe "
                f"{benchmark_payload['excess_sharpe']:+.2f}"
            )
    for label, values in regimes.items():
        print(f"  régimen {label:<5}    ret medio {values['mean_return'] * 100:+.4f}% · hit {values['hit_rate'] * 100:.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
