#!/usr/bin/env python3
"""Descriptive feasibility analysis for the P10.4 order-book pilot.

Reads captured top-10 depth files under data/orderbook/<SYMBOL>/<DATE>.csv.gz
and reports data quality, spreads, depth, imbalance and exploratory Spearman
IC against future mid returns. No strategy, no trial, no orders.

Usage:
    python scripts/analyze_orderbook.py
    python scripts/analyze_orderbook.py --out research/reports/orderbook-pilot-2026-12-30.md
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.orderbook import DEFAULT_HORIZONS_MS, analyze_orderbook_dir

DEFAULT_DATA = ROOT / "data" / "orderbook"
DEFAULT_OUT = ROOT / "research" / "reports" / "orderbook-pilot-2026-12-30.md"


def _fmt(value, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def render_markdown(result: dict) -> str:
    lines = [
        "# Piloto de order book — análisis descriptivo (P10.4, 2026-12-30)",
        "",
        f"Datos: `{result['data_dir']}`. Solo factibilidad; **sin estrategia ni trial**.",
        "",
        "## Resumen por símbolo",
        "",
        "| Símbolo | Archivos | Snapshots | Spread med / p95 (bps) | Depth med (USD) | Imbalance medio | Crossed | Gap med / p95 (ms) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for symbol, block in result["symbols"].items():
        days = block["days"]
        if not days:
            lines.append(f"| {symbol} | 0 | 0 | n/a | n/a | n/a | 0 | n/a |")
            continue
        snapshots = sum(day["summary"]["snapshots"] for day in days.values())
        crossed = sum(day["summary"]["crossed"] for day in days.values())
        spreads_med = [day["summary"]["median_spread_bps"] for day in days.values() if day["summary"]["median_spread_bps"] is not None]
        spreads_p95 = [day["summary"]["p95_spread_bps"] for day in days.values() if day["summary"]["p95_spread_bps"] is not None]
        depths = [day["summary"]["median_depth_usd"] for day in days.values() if day["summary"]["median_depth_usd"] is not None]
        imbalances = [day["summary"]["mean_imbalance"] for day in days.values() if day["summary"]["mean_imbalance"] is not None]
        gaps_med = [day["summary"]["median_gap_ms"] for day in days.values() if day["summary"]["median_gap_ms"] is not None]
        gaps_p95 = [day["summary"]["p95_gap_ms"] for day in days.values() if day["summary"]["p95_gap_ms"] is not None]
        lines.append(
            f"| {symbol} | {block['files']} | {snapshots} | "
            f"{_fmt(sum(spreads_med)/len(spreads_med) if spreads_med else None)} / "
            f"{_fmt(sum(spreads_p95)/len(spreads_p95) if spreads_p95 else None)} | "
            f"{_fmt(sum(depths)/len(depths) if depths else None, 0)} | "
            f"{_fmt(sum(imbalances)/len(imbalances) if imbalances else None, 4)} | {crossed} | "
            f"{_fmt(sum(gaps_med)/len(gaps_med) if gaps_med else None, 1)} / "
            f"{_fmt(sum(gaps_p95)/len(gaps_p95) if gaps_p95 else None, 1)} |"
        )
    lines += [
        "",
        "## IC exploratorio (Spearman, imbalance vs retorno futuro del mid)",
        "",
        "| Símbolo | Horizonte | N | IC imbalance | IC top-imbalance | |ret| medio (bps) | Días |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for symbol, block in result["symbols"].items():
        for horizon in result["horizons_ms"]:
            row = block["horizons"].get(str(horizon), {})
            label = f"{horizon // 1000}s"
            lines.append(
                f"| {symbol} | {label} | {row.get('n', 0)} | "
                f"{_fmt(row.get('mean_ic'), 3)} | {_fmt(row.get('mean_top_ic'), 3)} | "
                f"{_fmt(row.get('mean_abs_return_bps'), 3)} | {row.get('days', 0)} |"
            )
    lines += [
        "",
        "## Lectura",
        "",
        "- La captura actual tiene solo los días 23, 24 y 30-dic (con gap); sirve para",
        "  validar el pipeline y la calidad, **no** para concluir una estrategia.",
        "- El IC es exploratorio, por día y agregado; no corrige múltiples horizontes",
        "  ni costos. Cualquier señal requiere 4–6 semanas de captura y ficha pre-registrada.",
        "- Próximo paso: mantener `orderbook` corriendo y repetir este análisis cuando",
        "  haya suficientes días; evaluar spread efectivo/costos maker-taker antes de ficha.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Análisis descriptivo del piloto de order book (P10.4).")
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    symbols = tuple(s.strip().upper() for s in args.symbols.split(",") if s.strip())
    result = analyze_orderbook_dir(Path(args.data), symbols, DEFAULT_HORIZONS_MS)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0
    report = render_markdown(result)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nreporte escrito en {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
