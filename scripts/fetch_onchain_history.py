#!/usr/bin/env python3
"""Save free on-chain flow series for reproducible research.

Current source: DefiLlama aggregate stablecoin supply (daily, all chains).
Timestamps are normalized to milliseconds UTC at 00:00 (the snapshot time
from DefiLlama); ``available_at`` equals the timestamp because the value is a
point-in-time snapshot available at that instant.

Usage:
    python scripts/fetch_onchain_history.py
    python scripts/fetch_onchain_history.py --out data/history/onchain/stablecoin_supply.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from defillama import fetch_stablecoin_series  # noqa: E402

DEFAULT_OUT = ROOT / "data" / "history" / "onchain" / "stablecoin_supply.csv"


def write_stablecoin_supply(path: Path, series: list[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for point in series:
        ts_ms = int(point["timestamp"]) * 1000  # DefiLlama timestamps are seconds
        rows.append([ts_ms, ts_ms, f"{float(point['total_usd']):.2f}"])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "available_at", "total_usd"])
        writer.writerows(rows)
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Descarga supply total de stablecoins (DefiLlama).")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    series = fetch_stablecoin_series()
    count = write_stablecoin_supply(Path(args.out), series)
    print(f"stablecoin_supply: {count} filas -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
