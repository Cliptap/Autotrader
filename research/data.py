"""Load historical CSVs produced by scripts/fetch_history.py into Bars."""

from __future__ import annotations

import csv
from pathlib import Path

from research.engine import Bar


def load_klines(path: str | Path) -> list[Bar]:
    """Read a klines CSV (timestamp, available_at, open, high, low, close, ...)."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"no existe {source}")
    bars: list[Bar] = []
    with source.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"timestamp", "open", "high", "low", "close", "volume"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"faltan columnas en {source}: {', '.join(sorted(missing))}")
        for row in reader:
            try:
                bars.append(
                    Bar(
                        timestamp=int(row["timestamp"]),
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row["volume"]),
                        available_at=int(row.get("available_at") or row["timestamp"]),
                    )
                )
            except (TypeError, ValueError):
                continue
    bars.sort(key=lambda bar: bar.timestamp)
    return bars


def load_funding(path: str | Path) -> dict[int, float]:
    """Read a funding CSV (timestamp, interval_hours, funding_rate)."""
    source = Path(path)
    if not source.is_file():
        return {}
    rates: dict[int, float] = {}
    with source.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            try:
                rates[int(row["timestamp"])] = float(row["funding_rate"])
            except (KeyError, TypeError, ValueError):
                continue
    return rates


def load_onchain_series(path: str | Path, value_key: str = "total_usd") -> dict[int, float]:
    """Read an on-chain daily CSV (timestamp ms, value) into timestamp -> value."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"no existe {source}")
    series: dict[int, float] = {}
    with source.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"timestamp", value_key}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"faltan columnas en {source}: {', '.join(sorted(missing))}")
        for row in reader:
            try:
                series[int(row["timestamp"])] = float(row[value_key])
            except (KeyError, TypeError, ValueError):
                continue
    return series


def load_fng(path: str | Path) -> list[tuple[int, int, str]]:
    """Read the Fear & Greed CSV (timestamp, value, classification), sorted."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"no existe {source}")
    rows: list[tuple[int, int, str]] = []
    with source.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            try:
                rows.append(
                    (
                        int(row["timestamp"]),
                        int(float(row["value"])),
                        str(row.get("classification") or "").strip(),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
    rows.sort(key=lambda item: item[0])
    return rows


def load_symbols(directory: str | Path, symbols: list[str], interval: str, market: str = "spot") -> dict[str, list[Bar]]:
    """Load several symbols from <directory>/klines/<market>/<SYMBOL>/<interval>.csv."""
    root = Path(directory)
    series: dict[str, list[Bar]] = {}
    for symbol in symbols:
        path = root / "klines" / market / symbol.upper() / f"{interval}.csv"
        series[symbol.upper()] = load_klines(path)
    return series
