#!/usr/bin/env python3
"""Order-book depth capture pilot (free public Binance USDⓈ-M futures WS).

Subscribes to partial book depth streams (levels 5/10/20 @100ms) for a few
symbols and stores a sampled top-of-book + depth snapshot every N seconds as
one gzipped-CSV-member row per snapshot (append-safe/crash-safe) per symbol per
UTC day under ``data/orderbook/``.

No API keys, no orders: read-only market data for a future microstructure /
maker / short-horizon mean-reversion research card. For HFT-grade research this
sampling is too coarse; it is meant to measure spreads, depth, imbalance and
short-horizon predictability before investing in a heavier L2 capture.

Usage:
    python scripts/collect_orderbook.py
    python scripts/collect_orderbook.py --symbols BTCUSDT,ETHUSDT --interval-seconds 5
    python scripts/collect_orderbook.py --max-seconds 15   # smoke test
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import gzip
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEFAULT_OUT = ROOT / "data" / "orderbook"
DEFAULT_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT")
WS_BASE = "wss://fstream.binance.com/stream?streams="


def depth_columns(levels: int) -> list[str]:
    columns = ["timestamp_ms", "event_time_ms", "transaction_time_ms", "last_update_id"]
    for side in ("bid", "ask"):
        for index in range(levels):
            columns.extend([f"{side}_px_{index}", f"{side}_qty_{index}"])
    return columns


class OrderbookSampler:
    """Throttles incoming depth messages to one CSV row per symbol per interval."""

    def __init__(
        self,
        output_dir: Path | str = DEFAULT_OUT,
        symbols: tuple[str, ...] | list[str] = DEFAULT_SYMBOLS,
        interval_seconds: float = 5.0,
        levels: int = 10,
    ):
        if levels not in (5, 10, 20):
            raise ValueError("levels debe ser 5, 10 o 20")
        if interval_seconds <= 0:
            raise ValueError("interval_seconds debe ser > 0")
        self.output_dir = Path(output_dir)
        self.symbols = tuple(str(symbol).upper() for symbol in symbols)
        self.interval_ms = max(1, int(interval_seconds * 1000))
        self.levels = levels
        self.columns = depth_columns(levels)
        self.rows_written = {symbol: 0 for symbol in self.symbols}
        self._next_due: dict[str, int] = {symbol: 0 for symbol in self.symbols}
        self._latest: dict[str, dict] = {}

    def _parse(self, payload: dict) -> dict | None:
        if not isinstance(payload, dict):
            return None
        # Spot partial depth uses bids/asks; USDⓈ-M futures depth streams use b/a.
        raw_bids = payload.get("bids")
        if raw_bids is None:
            raw_bids = payload.get("b")
        raw_asks = payload.get("asks")
        if raw_asks is None:
            raw_asks = payload.get("a")
        if not isinstance(raw_bids, list) or not isinstance(raw_asks, list):
            return None
        try:
            bids = sorted(
                ((float(price), float(qty)) for price, qty in raw_bids[: self.levels * 2]),
                key=lambda item: -item[0],
            )[: self.levels]
            asks = sorted(
                ((float(price), float(qty)) for price, qty in raw_asks[: self.levels * 2]),
                key=lambda item: item[0],
            )[: self.levels]
        except (TypeError, ValueError):
            return None
        if not bids or not asks:
            return None
        return {
            "event_time_ms": payload.get("E", ""),
            "transaction_time_ms": payload.get("T", ""),
            "last_update_id": payload.get("u", payload.get("lastUpdateId", "")),
            "bids": bids,
            "asks": asks,
        }

    def _format_row(self, now_ms: int, snapshot: dict) -> list[str]:
        row = [
            str(int(now_ms)),
            str(snapshot.get("event_time_ms", "")),
            str(snapshot.get("transaction_time_ms", "")),
            str(snapshot.get("last_update_id", "")),
        ]
        for key in ("bids", "asks"):
            levels = snapshot[key]
            for index in range(self.levels):
                if index < len(levels):
                    price, qty = levels[index]
                    row.extend([f"{price:.10g}", f"{qty:.10g}"])
                else:
                    row.extend(["", ""])
        return row

    def _write_row(self, symbol: str, now_ms: int, row: list[str]) -> None:
        """Append one complete gzip member (crash-safe and readable while live)."""
        day = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).date().isoformat()
        path = self.output_dir / symbol / f"{day}.csv.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        is_new = not path.is_file() or path.stat().st_size == 0
        with gzip.open(path, "at", encoding="utf-8", newline="") as writer:
            if is_new:
                csv.writer(writer).writerow(self.columns)
            csv.writer(writer).writerow(row)

    def handle_message(self, symbol: str, payload: dict, now_ms: int) -> bool:
        """Store a sampled row if the interval elapsed. Returns True if written."""
        symbol = symbol.upper()
        if symbol not in self.rows_written:
            return False
        snapshot = self._parse(payload)
        if snapshot is None:
            return False
        self._latest[symbol] = snapshot
        if now_ms < self._next_due[symbol]:
            return False
        row = self._format_row(now_ms, snapshot)
        self._write_row(symbol, now_ms, row)
        self.rows_written[symbol] += 1
        self._next_due[symbol] = now_ms + self.interval_ms
        return True

    def close(self) -> None:
        """Nothing to flush: every row is a closed gzip member."""
        return None


def stream_url(symbols: tuple[str, ...] | list[str], levels: int = 10) -> str:
    streams = "/".join(f"{symbol.lower()}@depth{levels}@100ms" for symbol in symbols)
    return WS_BASE + streams


async def collect_async(
    output_dir: Path,
    symbols: tuple[str, ...],
    interval_seconds: float,
    levels: int,
    max_seconds: float = 0.0,
) -> int:
    import websockets

    url = stream_url(symbols, levels)
    sampler = OrderbookSampler(output_dir, symbols, interval_seconds, levels)
    started = time.monotonic()
    last_log = started
    backoff = 5.0
    try:
        while True:
            if max_seconds and time.monotonic() - started >= max_seconds:
                break
            try:
                async with websockets.connect(
                    url, ping_interval=20, ping_timeout=20, max_size=2**22, close_timeout=5
                ) as socket:
                    print(f"[{iso()}] conectado {url}", flush=True)
                    backoff = 5.0
                    async for raw in socket:
                        now_ms = int(time.time() * 1000)
                        try:
                            message = json.loads(raw)
                        except (TypeError, ValueError):
                            continue
                        if not isinstance(message, dict):
                            continue
                        payload = message.get("data", message)
                        stream = str(message.get("stream", ""))
                        symbol = stream.split("@", 1)[0].upper() if stream else ""
                        if not symbol:
                            symbol = str(payload.get("s", "")).upper()
                        if symbol:
                            try:
                                sampler.handle_message(symbol, payload, now_ms)
                            except OSError as exc:
                                print(f"[{iso()}] error escritura {symbol}: {exc}", flush=True)
                        if time.monotonic() - last_log >= 60:
                            last_log = time.monotonic()
                            print(
                                f"[{iso()}] rows {sampler.rows_written}",
                                flush=True,
                            )
                        if max_seconds and time.monotonic() - started >= max_seconds:
                            break
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - reconnect on any network error
                print(f"[{iso()}] desconexión: {exc}; reintento en {backoff:.0f}s", flush=True)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60.0)
    finally:
        sampler.close()
        if any(sampler.rows_written.values()):
            print(f"[{iso()}] sampler cerrado; total {sampler.rows_written}", flush=True)
    return sum(sampler.rows_written.values())


def iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Captura piloto de order book (Binance USDⓈ-M, público).")
    parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    parser.add_argument("--interval-seconds", type=float, default=5.0)
    parser.add_argument("--levels", type=int, choices=(5, 10, 20), default=10)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument(
        "--max-seconds",
        type=float,
        default=0.0,
        help="cortar tras N segundos (0 = indefinido; para smoke tests)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    symbols = tuple(item.strip().upper() for item in args.symbols.split(",") if item.strip())
    try:
        asyncio.run(
            collect_async(
                Path(args.out),
                symbols,
                args.interval_seconds,
                args.levels,
                args.max_seconds,
            )
        )
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
