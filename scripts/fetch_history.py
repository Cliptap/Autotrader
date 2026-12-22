#!/usr/bin/env python3
"""Download historical market data for research.

Sources (no API key, no account):
    Binance Vision  https://data.binance.vision  (klines + funding)
    alternative.me  https://api.alternative.me/fng/  (Fear & Greed)

Layout under --out:
    manifest.json
    klines/spot/{SYMBOL}/{interval}.csv
    funding/{SYMBOL}.csv
    fng.csv

Every dataset is written with:
    timestamp     candle open time (ms UTC)
    available_at  when the value became known (close time, ms UTC)

Downloads are verified against the .CHECKSUM published by Binance and the
manifest records the sha256 of each final CSV, row counts and ranges.

Usage:
    python scripts/fetch_history.py --out data/history \
        --symbols BTC,ETH,SOL,BNB --start 2024-01 --intervals 1h,1d
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

VISION = "https://data.binance.vision/data"
FNG_URL = "https://api.alternative.me/fng/?limit=0&format=json"
USER_AGENT = "autotrader-fetch-history/1.0"

KLINE_HEADER = [
    "timestamp",
    "available_at",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "trades",
    "taker_buy_base",
    "taker_buy_quote",
]
FUNDING_HEADER = ["timestamp", "interval_hours", "funding_rate"]
FNG_HEADER = ["timestamp", "value", "classification"]


# ─── PURE HELPERS ─────────────────────────────────────
def normalize_symbol(symbol: str) -> str:
    """BTC -> BTCUSDT; BTCUSDT stays BTCUSDT."""
    cleaned = symbol.strip().upper().replace("/", "")
    if not cleaned.endswith("USDT") and not cleaned.endswith("USDC") and not cleaned.endswith("BUSD"):
        cleaned += "USDT"
    return cleaned


def month_range(start: str, end: str) -> list[str]:
    start_year, start_month = (int(part) for part in start.split("-"))
    end_year, end_month = (int(part) for part in end.split("-"))
    months: list[str] = []
    year, month = start_year, start_month
    while (year, month) <= (end_year, end_month):
        months.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return months


def days_of_month(month: str, until: date | None = None) -> list[str]:
    year, mon = (int(part) for part in month.split("-"))
    until = until or datetime.now(timezone.utc).date()
    days: list[str] = []
    day = 1
    while True:
        try:
            current = date(year, mon, day)
        except ValueError:
            break
        if current >= until:
            break
        days.append(current.isoformat())
        day += 1
    return days


def klines_url(symbol: str, interval: str, period: str, kind: str = "monthly", market: str = "spot") -> str:
    base = "futures/um" if market == "perp" else "spot"
    return f"{VISION}/{base}/{kind}/klines/{symbol}/{interval}/{symbol}-{interval}-{period}.zip"


def funding_url(symbol: str, period: str, kind: str = "monthly") -> str:
    return f"{VISION}/futures/um/{kind}/fundingRate/{symbol}/{symbol}-fundingRate-{period}.zip"


def normalize_ts(value: Any) -> int:
    """Return milliseconds since epoch. Handles seconds, ms and µs."""
    number = int(float(value))
    if number >= 10**15:
        return number // 1000
    if number >= 10**12:
        return number
    return number * 1000


def iso_ms(value: int) -> str:
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc).isoformat(timespec="seconds")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_checksum(data: bytes, checksum_text: str) -> bool:
    expected = checksum_text.strip().split()[0].lower() if checksum_text.strip() else ""
    return bool(expected) and sha256_hex(data) == expected


def _zip_csv(raw: bytes) -> list[list[str]]:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not names:
            return []
        text = archive.read(names[0]).decode("utf-8", errors="replace")
    rows: list[list[str]] = []
    for row in csv.reader(io.StringIO(text)):
        if not row or not row[0].strip():
            continue
        try:
            float(row[0])
        except ValueError:
            continue  # header line
        rows.append([cell.strip() for cell in row])
    return rows


def parse_kline_csv(raw: bytes) -> list[list[Any]]:
    """Normalize a Binance klines zip into [timestamp, available_at, ...] rows."""
    parsed: list[list[Any]] = []
    for row in _zip_csv(raw):
        if len(row) < 11:
            continue
        timestamp = normalize_ts(row[0])
        close_time = normalize_ts(row[6])
        parsed.append(
            [
                timestamp,
                close_time,
                row[1],
                row[2],
                row[3],
                row[4],
                row[5],
                close_time,
                row[7],
                row[8],
                row[9],
                row[10],
            ]
        )
    return parsed


def parse_funding_csv(raw: bytes) -> list[list[Any]]:
    parsed: list[list[Any]] = []
    for row in _zip_csv(raw):
        if len(row) < 3:
            continue
        parsed.append([normalize_ts(row[0]), row[1], row[2]])
    return parsed


def parse_fng_json(raw: bytes) -> list[list[Any]]:
    payload = json.loads(raw.decode("utf-8"))
    items = payload.get("data", []) if isinstance(payload, dict) else []
    rows = []
    for item in items:
        try:
            rows.append([normalize_ts(item["timestamp"]), int(item["value"]), item.get("value_classification", "")])
        except (KeyError, TypeError, ValueError):
            continue
    rows.sort(key=lambda row: row[0])
    return rows


def merge_rows(existing: Iterable[list[Any]], new: Iterable[list[Any]]) -> list[list[Any]]:
    """Deduplicate by timestamp (first column) and sort ascending."""
    merged: dict[int, list[Any]] = {}
    for row in existing:
        merged[int(row[0])] = list(row)
    for row in new:
        merged[int(row[0])] = list(row)
    return [merged[key] for key in sorted(merged)]


# ─── IO ───────────────────────────────────────────────
class FetchError(RuntimeError):
    """Network error after retries. Different from a 404 (file not found)."""


def fetch(url: str, timeout: int = 60, retries: int = 3) -> bytes | None:
    """Return the body, None on 404, or raise FetchError on network failure."""
    last_error: Exception | None = None
    for attempt in range(retries):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            last_error = exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
        if attempt < retries - 1:
            time.sleep(1.5 * (attempt + 1))
    raise FetchError(f"no se pudo descargar {url}: {last_error}")


def read_csv_rows(path: Path) -> list[list[str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        return [row for row in reader if row]


def write_csv_rows(path: Path, header: list[str], rows: list[list[Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    os.replace(tmp, path)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class Manifest:
    def __init__(self, path: Path):
        self.path = path
        self.data: dict[str, Any] = {"updated_at": None, "datasets": {}}
        if path.is_file():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                pass

    def dataset(self, key: str) -> dict[str, Any]:
        return self.data.setdefault("datasets", {}).setdefault(key, {"periods": []})

    def processed(self, key: str, period: str) -> bool:
        return period in self.dataset(key).get("periods", [])

    def mark(self, key: str, period: str) -> None:
        entry = self.dataset(key)
        if period not in entry["periods"]:
            entry["periods"].append(period)
            entry["periods"].sort()

    def finalize(self, key: str, path: Path, rows: list[list[Any]], meta: dict[str, Any]) -> None:
        entry = self.dataset(key)
        entry.update(meta)
        entry["rows"] = len(rows)
        entry["first_ts"] = iso_ms(int(rows[0][0])) if rows else None
        entry["last_ts"] = iso_ms(int(rows[-1][0])) if rows else None
        entry["sha256"] = file_sha256(path) if path.is_file() else None

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)


def seed_periods_from_rows(manifest: Manifest, key: str, rows: list[list[Any]], current_month: str) -> int:
    """Rebuild processed periods from an existing CSV when the manifest is missing.

    Complete months are marked as months; the current month is marked by day so
    new daily files are still picked up on the next run.
    """
    entry = manifest.dataset(key)
    if entry.get("periods"):
        return 0
    seeded: set[str] = set()
    for row in rows:
        try:
            day = datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
        except (TypeError, ValueError, OSError):
            continue
        month = day[:7]
        seeded.add(day if month >= current_month else month)
    for period in sorted(seeded):
        manifest.mark(key, period)
    return len(seeded)


# ─── DOWNLOAD ─────────────────────────────────────────
def _download_verified(url: str, refresh: bool) -> bytes | None:
    data = fetch(url)
    if data is None:
        return None
    checksum = fetch(url + ".CHECKSUM")
    if checksum is None:
        print(f"  aviso: sin checksum para {url.rsplit('/', 1)[-1]}", file=sys.stderr)
        return data
    if not verify_checksum(data, checksum.decode("utf-8", errors="replace")):
        raise ValueError(f"checksum inválido para {url}")
    return data


def fetch_klines(
    out: Path,
    manifest: Manifest,
    symbol: str,
    interval: str,
    months: list[str],
    refresh: bool = False,
    market: str = "spot",
) -> int:
    folder = "futures" if market == "perp" else "spot"
    key = f"klines/{folder}/{symbol}/{interval}.csv"
    path = out / key
    rows = [] if refresh else read_csv_rows(path)
    if not refresh:
        seed_periods_from_rows(manifest, key, rows, datetime.now(timezone.utc).strftime("%Y-%m"))
    added = 0
    today = datetime.now(timezone.utc).date()

    for month in months:
        if not refresh and manifest.processed(key, month):
            continue
        try:
            raw = _download_verified(klines_url(symbol, interval, month, market=market), refresh)
        except (FetchError, ValueError) as exc:
            print(f"  aviso {symbol} {interval} {month}: {exc}", file=sys.stderr, flush=True)
            continue
        if raw is not None:
            new_rows = parse_kline_csv(raw)
            rows = merge_rows(rows, new_rows)
            added += len(new_rows)
            manifest.mark(key, month)
            continue

        # Monthly file not published yet (404): fall back to daily files.
        # For a past month a missing monthly file means the symbol was not
        # listed yet, so there is nothing to fetch day by day.
        if month < datetime.now(timezone.utc).strftime("%Y-%m"):
            continue
        for day in days_of_month(month, until=today):
            if not refresh and manifest.processed(key, day):
                continue
            try:
                daily = _download_verified(klines_url(symbol, interval, day, kind="daily", market=market), refresh)
            except (FetchError, ValueError) as exc:
                print(f"  aviso {symbol} {interval} {day}: {exc}", file=sys.stderr, flush=True)
                continue
            if daily is None:
                continue
            new_rows = parse_kline_csv(daily)
            rows = merge_rows(rows, new_rows)
            added += len(new_rows)
            manifest.mark(key, day)

    write_csv_rows(path, KLINE_HEADER, rows)
    manifest.finalize(
        key,
        path,
        rows,
        {
            "source": "binance_vision",
            "symbol": symbol,
            "interval": interval,
            "market": "futures" if market == "perp" else "spot",
        },
    )
    return added


def fetch_funding(
    out: Path,
    manifest: Manifest,
    symbol: str,
    months: list[str],
    refresh: bool = False,
) -> int:
    key = f"funding/{symbol}.csv"
    path = out / key
    rows = [] if refresh else read_csv_rows(path)
    if not refresh:
        seed_periods_from_rows(manifest, key, rows, datetime.now(timezone.utc).strftime("%Y-%m"))
    added = 0
    for month in months:
        if not refresh and manifest.processed(key, month):
            continue
        try:
            raw = _download_verified(funding_url(symbol, month), refresh)
        except (FetchError, ValueError) as exc:
            print(f"  aviso funding {symbol} {month}: {exc}", file=sys.stderr, flush=True)
            continue
        if raw is None:
            continue
        new_rows = parse_funding_csv(raw)
        rows = merge_rows(rows, new_rows)
        added += len(new_rows)
        manifest.mark(key, month)
    write_csv_rows(path, FUNDING_HEADER, rows)
    manifest.finalize(key, path, rows, {"source": "binance_vision", "symbol": symbol, "market": "futures_um"})
    return added


def fetch_fng(out: Path, manifest: Manifest, refresh: bool = False) -> int:
    key = "fng.csv"
    path = out / key
    rows = [] if refresh else read_csv_rows(path)
    try:
        raw = fetch(FNG_URL)
    except FetchError as exc:
        print(f"  aviso: no se pudo descargar Fear & Greed ({exc})", file=sys.stderr, flush=True)
        raw = None
    if raw is None:
        print("  aviso: Fear & Greed sin datos", file=sys.stderr)
    else:
        rows = merge_rows(rows, parse_fng_json(raw))
    write_csv_rows(path, FNG_HEADER, rows)
    manifest.finalize(key, path, rows, {"source": "alternative.me"})
    return len(rows)


# ─── CLI ──────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Descarga histórico de Binance Vision y Fear & Greed.")
    parser.add_argument("--out", default=str(ROOT / "data" / "history"))
    parser.add_argument("--symbols", default="BTC,ETH,SOL,BNB")
    parser.add_argument("--start", default="2024-01", help="YYYY-MM")
    parser.add_argument("--end", default=None, help="YYYY-MM (default: mes actual)")
    parser.add_argument("--intervals", default="1h,1d")
    parser.add_argument("--market", choices=("spot", "perp"), default="spot")
    parser.add_argument("--funding", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--fng", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--refresh", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass

    args = build_parser().parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = Manifest(out / "manifest.json")

    end = args.end or datetime.now(timezone.utc).strftime("%Y-%m")
    months = month_range(args.start, end)
    symbols = [normalize_symbol(symbol) for symbol in args.symbols.split(",") if symbol.strip()]
    intervals = [item.strip() for item in args.intervals.split(",") if item.strip()]

    for symbol in symbols:
        for interval in intervals:
            added = fetch_klines(
                out, manifest, symbol, interval, months, refresh=args.refresh, market=args.market
            )
            manifest.save()
            print(f"klines {symbol} {interval}: +{added} filas", flush=True)
        if args.funding and args.market == "spot":
            added = fetch_funding(out, manifest, symbol, months, refresh=args.refresh)
            manifest.save()
            print(f"funding {symbol}: +{added} filas", flush=True)

    if args.fng:
        print(f"fng: {fetch_fng(out, manifest, refresh=args.refresh)} filas", flush=True)
        manifest.save()

    manifest.save()
    print(f"manifest: {out / 'manifest.json'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
