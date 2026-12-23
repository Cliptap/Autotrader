#!/usr/bin/env python3
"""Fetch daily Deribit DVOL (implied volatility index) history to CSV.

Uses the free public API in 365-day chunks (the API returns limited points per
request) and writes data/history/deribit/dvol_<CUR>.csv with
``timestamp,open,high,low,close`` (timestamp in ms UTC).

Usage:
    python scripts/fetch_deribit_dvol.py
    python scripts/fetch_deribit_dvol.py --currencies BTC,ETH --start 2021-01-01
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from deribit import _get_json, parse_dvol  # noqa: E402

DEFAULT_OUT = ROOT / "data" / "history" / "deribit"
MS_PER_DAY = 86_400_000


def fetch_dvol_history(currency: str, start_ms: int, end_ms: int, step_days: int = 365) -> list[dict]:
    merged: dict[int, dict] = {}
    cursor = start_ms
    while cursor < end_ms:
        chunk_end = min(cursor + step_days * MS_PER_DAY, end_ms)
        raw = _get_json(
            "/public/get_volatility_index_data",
            {
                "currency": currency.upper(),
                "start_timestamp": cursor,
                "end_timestamp": chunk_end,
                "resolution": "1D",
            },
        )
        for point in parse_dvol(raw):
            merged[int(point["timestamp"])] = point
        cursor = chunk_end
    return [merged[ts] for ts in sorted(merged)]


def write_dvol_csv(path: Path, points: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "open", "high", "low", "close"])
        for point in points:
            writer.writerow(
                [
                    int(point["timestamp"]),
                    f"{point['open']:.6g}",
                    f"{point['high']:.6g}",
                    f"{point['low']:.6g}",
                    f"{point['close']:.6g}",
                ]
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Descarga DVOL diario de Deribit (público).")
    parser.add_argument("--currencies", default="BTC,ETH")
    parser.add_argument("--start", default="2021-01-01")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    start = datetime.fromisoformat(args.start).replace(tzinfo=timezone.utc)
    start_ms = int(start.timestamp() * 1000)
    end_ms = int(time.time() * 1000)
    for currency in [item.strip().upper() for item in args.currencies.split(",") if item.strip()]:
        points = fetch_dvol_history(currency, start_ms, end_ms)
        path = Path(args.out) / f"dvol_{currency}.csv"
        write_dvol_csv(path, points)
        first = datetime.fromtimestamp(points[0]["timestamp"] / 1000, tz=timezone.utc).date()
        last = datetime.fromtimestamp(points[-1]["timestamp"] / 1000, tz=timezone.utc).date()
        print(f"{currency}: {len(points)} puntos {first} -> {last} -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
