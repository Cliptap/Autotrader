#!/usr/bin/env python3
"""Cache US equity daily bars from Yahoo Finance for the research harness.

Usage:
    python scripts/fetch_stock_history.py --symbols KMX,SPY --start 2026-10-14
    python scripts/fetch_stock_history.py --symbols KMX --refresh
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.stocks import sync_stock_history  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Descarga barras diarias de acciones (Yahoo) a data/history.")
    parser.add_argument("--symbols", required=True, help="tickers separados por coma")
    parser.add_argument("--start", default="2026-10-14")
    parser.add_argument("--end", default=datetime.now(timezone.utc).date().isoformat())
    parser.add_argument("--data", default=str(ROOT / "data" / "history"))
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    symbols = [symbol.strip().upper() for symbol in args.symbols.split(",") if symbol.strip()]
    report = sync_stock_history(symbols, Path(args.data), args.start, args.end, refresh=args.refresh)
    errors = {symbol: value for symbol, value in report.items() if isinstance(value, str)}
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for symbol, value in report.items():
            print(f"{symbol:<8} {value}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
