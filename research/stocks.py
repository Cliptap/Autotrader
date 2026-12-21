"""Fetch and cache US equity daily bars from Yahoo Finance for research.

Bars are written in the same CSV layout as `data/history/klines`, under
``<data>/klines/stocks/<SYMBOL>/1d.csv`` so `research.data.load_symbols(...,
market="stocks")` can read them.

Prices are adjusted by ``adjclose / close`` so splits and dividends do not
create artificial jumps. The daily timestamp is the Yahoo bar timestamp (UTC)
and ``available_at`` is the approximate session close (timestamp + 6.5 h).
"""

from __future__ import annotations

import csv
import json
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from research.engine import Bar

YAHOO_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?period1={start}&period2={end}&interval=1d&events=div%2Csplit"
)
USER_AGENT = "Mozilla/5.0 autotrader-research/1.0"
SESSION_MS = int(6.5 * 3600 * 1000)


class StockDataError(RuntimeError):
    pass


def _epoch(day: date | str, end_of_day: bool = False) -> int:
    value = day if isinstance(day, date) else date.fromisoformat(str(day)[:10])
    moment = datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    if end_of_day:
        moment += timedelta(days=1)
    return int(moment.timestamp())


def _at(values: list | None, index: int) -> float | None:
    if not values or index >= len(values):
        return None
    value = values[index]
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_yahoo_daily(payload: dict) -> list[Bar]:
    """Pure parser for a Yahoo chart API daily response."""
    chart = payload.get("chart") if isinstance(payload, dict) else None
    results = (chart or {}).get("result") or []
    if not results:
        error = (chart or {}).get("error") if isinstance(chart, dict) else None
        raise StockDataError(f"Yahoo sin resultado: {error or payload!r}")
    result = results[0] or {}
    timestamps = result.get("timestamp") or []
    indicators = result.get("indicators") or {}
    quote_list = indicators.get("quote") or [{}]
    quote = quote_list[0] if quote_list else {}
    adj_list = indicators.get("adjclose") or [{}]
    adjusted = (adj_list[0] if adj_list else {}).get("adjclose") or []

    bars: list[Bar] = []
    for index, ts in enumerate(timestamps):
        try:
            ts_ms = int(ts) * 1000
        except (TypeError, ValueError):
            continue
        close_raw = _at(quote.get("close"), index)
        if close_raw is None or close_raw <= 0:
            continue
        open_raw = _at(quote.get("open"), index) or close_raw
        high_raw = _at(quote.get("high"), index) or close_raw
        low_raw = _at(quote.get("low"), index) or close_raw
        adj = _at(adjusted, index)
        factor = adj / close_raw if adj and adj > 0 else 1.0
        volume = _at(quote.get("volume"), index) or 0.0
        bars.append(
            Bar(
                timestamp=ts_ms,
                open=open_raw * factor,
                high=high_raw * factor,
                low=low_raw * factor,
                close=close_raw * factor,
                volume=volume,
                available_at=ts_ms + SESSION_MS,
            )
        )
    bars.sort(key=lambda bar: bar.timestamp)
    return bars


def fetch_yahoo_daily(symbol: str, start: date | str, end: date | str, timeout: int = 25) -> list[Bar]:
    url = YAHOO_URL.format(
        symbol=urllib.request.quote(symbol.upper()),
        start=_epoch(start),
        end=_epoch(end, end_of_day=True),
    )
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            payload = json.loads(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        raise StockDataError(f"HTTP {exc.code} en Yahoo para {symbol}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise StockDataError(f"error Yahoo para {symbol}: {exc}") from exc
    return parse_yahoo_daily(payload)


def stock_csv_path(symbol: str, directory: Path, interval: str = "1d") -> Path:
    return Path(directory) / "klines" / "stocks" / symbol.upper() / f"{interval}.csv"


def write_bars_csv(path: Path, bars: list[Bar]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "available_at", "open", "high", "low", "close", "volume"])
        for bar in bars:
            writer.writerow(
                [
                    bar.timestamp,
                    bar.available_at,
                    f"{bar.open:.10g}",
                    f"{bar.high:.10g}",
                    f"{bar.low:.10g}",
                    f"{bar.close:.10g}",
                    f"{bar.volume:.10g}",
                ]
            )


def sync_stock_history(
    symbols: list[str],
    directory: Path,
    start: date | str,
    end: date | str,
    refresh: bool = False,
    pause_seconds: float = 0.15,
) -> dict[str, int | str]:
    """Ensure every symbol has a cached CSV. Returns bars count or error text."""
    report: dict[str, int | str] = {}
    for symbol in dict.fromkeys(name.upper() for name in symbols):
        path = stock_csv_path(symbol, directory)
        if path.is_file() and not refresh:
            report[symbol] = sum(1 for _ in path.open(encoding="utf-8")) - 1
            continue
        try:
            bars = fetch_yahoo_daily(symbol, start, end)
        except StockDataError as exc:
            report[symbol] = f"error: {exc}"
            continue
        if not bars:
            report[symbol] = "error: sin barras en el rango"
            continue
        write_bars_csv(path, bars)
        report[symbol] = len(bars)
        time.sleep(pause_seconds)
    return report
