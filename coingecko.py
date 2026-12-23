#!/usr/bin/env python3
"""CoinGecko free public API: market caps, volumes, supply and global dominance.

Read-only public endpoints. Works without a key at the public rate limit; set
COINGECKO_API_KEY (demo key) to authenticate with the x-cg-demo-api-key header.

Usage:
    python coingecko.py global
    python coingecko.py markets --top 10
    python coingecko.py markets --ids bitcoin,ethereum --json
    python coingecko.py chart --id bitcoin --days 30
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BASE_URL = "https://api.coingecko.com/api/v3"
USER_AGENT = "autotrader-coingecko/1.0"
API_KEY_ENV = "COINGECKO_API_KEY"


class CoinGeckoError(RuntimeError):
    """Error talking to the public CoinGecko API."""


# ─── HTTP ─────────────────────────────────────────────
def _get_json(
    path: str,
    params: dict[str, Any] | None = None,
    timeout: int = 30,
    retries: int = 2,
) -> Any:
    url = f"{BASE_URL}{path}"
    if params:
        clean = {key: value for key, value in params.items() if value is not None}
        url = f"{url}?{urllib.parse.urlencode(clean)}"
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    api_key = os.environ.get(API_KEY_ENV, "").strip()
    if api_key:
        headers["x-cg-demo-api-key"] = api_key
    request = urllib.request.Request(url, headers=headers)

    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if isinstance(payload, dict) and payload.get("error"):
                raise CoinGeckoError(f"CoinGecko API error: {payload['error']}")
            return payload
        except urllib.error.HTTPError as exc:
            body = _error_body(exc)
            if exc.code == 429:
                last_error = CoinGeckoError(
                    "CoinGecko rate limit (HTTP 429); esperá o configurá "
                    f"{API_KEY_ENV} con una demo key"
                )
            else:
                last_error = CoinGeckoError(f"CoinGecko HTTP {exc.code}: {body or exc.reason}")
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise last_error from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = CoinGeckoError(f"CoinGecko inaccesible: {exc}")
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise last_error from exc
        except ValueError as exc:
            raise CoinGeckoError("CoinGecko devolvió JSON inválido") from exc
    raise last_error or CoinGeckoError("CoinGecko falló sin detalle")


def _error_body(exc: urllib.error.HTTPError) -> str:
    try:
        return exc.read().decode("utf-8", errors="replace")[:300]
    except (AttributeError, OSError, ValueError):
        return ""


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _round(value: float | None, digits: int = 4) -> float | None:
    if value is None:
        return None
    return round(value, digits)


# ─── PARSING ──────────────────────────────────────────
def parse_market(raw: dict[str, Any]) -> dict[str, Any]:
    market_cap = _as_float(raw.get("market_cap"))
    volume = _as_float(raw.get("total_volume"))
    ratio = volume / market_cap if market_cap and volume is not None else None
    change_24h = raw.get("price_change_percentage_24h")
    if change_24h is None:
        change_24h = raw.get("price_change_percentage_24h_in_currency")
    return {
        "id": str(raw.get("id") or ""),
        "symbol": str(raw.get("symbol") or "").upper(),
        "name": str(raw.get("name") or ""),
        "price": _as_float(raw.get("current_price")),
        "market_cap": market_cap,
        "market_cap_rank": raw.get("market_cap_rank"),
        "volume_24h": volume,
        "volume_to_mcap": _round(ratio, 6),
        "change_24h_pct": _as_float(change_24h),
        "change_7d_pct": _as_float(raw.get("price_change_percentage_7d_in_currency")),
        "change_30d_pct": _as_float(raw.get("price_change_percentage_30d_in_currency")),
        "circulating_supply": _as_float(raw.get("circulating_supply")),
        "total_supply": _as_float(raw.get("total_supply")),
        "max_supply": _as_float(raw.get("max_supply")),
        "fully_diluted_valuation": _as_float(raw.get("fully_diluted_valuation")),
        "last_updated": raw.get("last_updated"),
    }


def fetch_markets(
    ids: str | None = None,
    top: int | None = None,
    vs_currency: str = "usd",
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "vs_currency": vs_currency,
        "price_change_percentage": "24h,7d,30d",
        "sparkline": "false",
    }
    if ids:
        params["ids"] = ids
        params["per_page"] = 250
        params["page"] = 1
    else:
        params["order"] = "market_cap_desc"
        params["per_page"] = top or 10
        params["page"] = 1
    raw = _get_json("/coins/markets", params)
    rows = [parse_market(item) for item in (raw if isinstance(raw, list) else []) if isinstance(item, dict)]
    rows.sort(key=lambda row: row["market_cap"] or 0.0, reverse=True)
    return rows


def parse_global(raw: dict[str, Any]) -> dict[str, Any]:
    data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    total_market_cap = data.get("total_market_cap") if isinstance(data, dict) else {}
    total_volume = data.get("total_volume") if isinstance(data, dict) else {}
    dominance = data.get("market_cap_percentage") if isinstance(data, dict) else {}
    market_cap_usd = _as_float(total_market_cap.get("usd")) if isinstance(total_market_cap, dict) else None
    volume_usd = _as_float(total_volume.get("usd")) if isinstance(total_volume, dict) else None
    top_dominance = {}
    if isinstance(dominance, dict):
        ordered = sorted(
            ((str(key), _as_float(value)) for key, value in dominance.items()),
            key=lambda item: item[1] or 0.0,
            reverse=True,
        )
        top_dominance = {key: _round(value, 2) for key, value in ordered[:8]}
    return {
        "total_market_cap_usd": market_cap_usd,
        "total_volume_usd": volume_usd,
        "volume_to_mcap": _round(volume_usd / market_cap_usd, 6) if market_cap_usd and volume_usd is not None else None,
        "market_cap_change_24h_pct": _as_float(data.get("market_cap_change_percentage_24h_usd")) if isinstance(data, dict) else None,
        "dominance_pct": top_dominance,
        "updated_at": data.get("updated_at") if isinstance(data, dict) else None,
    }


def fetch_global() -> dict[str, Any]:
    return parse_global(_get_json("/global"))


def _series_map(rows: Any) -> dict[int, float]:
    points: dict[int, float] = {}
    for pair in rows or []:
        if not isinstance(pair, (list, tuple)) or len(pair) < 2:
            continue
        try:
            points[int(pair[0])] = float(pair[1])
        except (TypeError, ValueError):
            continue
    return points


def parse_chart(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize prices/market_caps/total_volumes into one timestamp-sorted series."""
    prices = _series_map(raw.get("prices"))
    caps = _series_map(raw.get("market_caps"))
    volumes = _series_map(raw.get("total_volumes"))
    timestamps = sorted(set(prices) | set(caps) | set(volumes))
    return [
        {
            "timestamp": timestamp,
            "price": prices.get(timestamp),
            "market_cap": caps.get(timestamp),
            "volume": volumes.get(timestamp),
        }
        for timestamp in timestamps
    ]


def fetch_chart(coin_id: str, days: int = 30, vs_currency: str = "usd") -> list[dict[str, Any]]:
    raw = _get_json(
        f"/coins/{urllib.parse.quote(coin_id)}/market_chart",
        {"vs_currency": vs_currency, "days": days},
    )
    return parse_chart(raw if isinstance(raw, dict) else {})


def downsample(series: list[dict[str, Any]], max_points: int = 120) -> list[dict[str, Any]]:
    if max_points <= 0 or len(series) <= max_points:
        return series
    if max_points == 1:
        return [series[-1]]
    step = (len(series) - 1) / (max_points - 1)
    indices = sorted({round(index * step) for index in range(max_points)})
    return [series[index] for index in indices if 0 <= index < len(series)]


def summarize_chart(series: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize a normalized market-chart series."""
    if not series:
        raise ValueError("serie vacía")
    cleaned = [row for row in series if row.get("price") is not None]
    if not cleaned:
        raise ValueError("serie sin precios")

    def pct_change(start: float | None, end: float | None) -> float | None:
        if start is None or end is None or start == 0:
            return None
        return (end / start - 1.0) * 100.0

    first, last = cleaned[0], cleaned[-1]
    last_cap = last.get("market_cap")
    last_volume = last.get("volume")
    prices = [row["price"] for row in cleaned]
    return {
        "points": len(cleaned),
        "start_timestamp": first["timestamp"],
        "end_timestamp": last["timestamp"],
        "start_price": first["price"],
        "latest_price": last["price"],
        "price_change_pct": _round(pct_change(first.get("price"), last.get("price")), 2),
        "latest_market_cap": last_cap,
        "market_cap_change_pct": _round(pct_change(first.get("market_cap"), last_cap), 2),
        "latest_volume": last_volume,
        "volume_change_pct": _round(pct_change(first.get("volume"), last_volume), 2),
        "volume_to_mcap": _round(last_volume / last_cap, 6) if last_cap and last_volume is not None else None,
        "high_price": max(prices),
        "low_price": min(prices),
    }


# ─── CLI ──────────────────────────────────────────────
def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, (int, float)):
        return f"{value:,.{digits}f}"
    return str(value)


def _fmt_pct(value: Any) -> str:
    return "—" if value is None else f"{value:+.2f}%"


def _fmt_usd(value: Any) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if abs(number) >= 1e12:
        return f"${number / 1e12:.2f}T"
    if abs(number) >= 1e9:
        return f"${number / 1e9:.2f}B"
    if abs(number) >= 1e6:
        return f"${number / 1e6:.2f}M"
    if abs(number) >= 1e3:
        return f"${number / 1e3:.1f}K"
    return f"${number:,.4f}" if abs(number) < 1 else f"${number:,.2f}"


def cmd_global(args: argparse.Namespace) -> int:
    data = fetch_global()
    if args.json:
        print(json.dumps(data, indent=2, default=str))
        return 0
    print("CoinGecko global")
    print(
        f"  market cap {_fmt_usd(data['total_market_cap_usd'])} · "
        f"volumen 24h {_fmt_usd(data['total_volume_usd'])} · "
        f"cambio mcap 24h {_fmt_pct(data['market_cap_change_24h_pct'])} · "
        f"vol/mcap {_fmt(data['volume_to_mcap'], 4)}"
    )
    dominance = " · ".join(f"{key} {value:.1f}%" for key, value in data["dominance_pct"].items())
    if dominance:
        print(f"  dominancia: {dominance}")
    return 0


def cmd_markets(args: argparse.Namespace) -> int:
    rows = fetch_markets(ids=args.ids, top=args.top, vs_currency=args.vs)
    if args.json:
        print(json.dumps(rows, indent=2, default=str))
        return 0
    if not rows:
        print("sin activos que cumplan el filtro")
        return 0
    print(f"CoinGecko markets ({args.vs})")
    print(
        f"{'#':>3} {'id':<14} {'precio':>12} {'mcap':>10} {'vol 24h':>10} "
        f"{'vol/mcap':>8} {'24h':>8} {'7d':>8} {'30d':>8}"
    )
    print("-" * 96)
    for row in rows:
        rank = row["market_cap_rank"] or "—"
        print(
            f"{rank:>3} {row['id']:<14} {_fmt_usd(row['price']):>12} "
            f"{_fmt_usd(row['market_cap']):>10} {_fmt_usd(row['volume_24h']):>10} "
            f"{_fmt(row['volume_to_mcap'], 4):>8} {_fmt_pct(row['change_24h_pct']):>8} "
            f"{_fmt_pct(row['change_7d_pct']):>8} {_fmt_pct(row['change_30d_pct']):>8}"
        )
    return 0


def cmd_chart(args: argparse.Namespace) -> int:
    series = fetch_chart(args.id, days=args.days, vs_currency=args.vs)
    summary = summarize_chart(series)
    if args.series:
        summary["series"] = downsample(series, max_points=args.series_points)
    if args.json:
        print(json.dumps({"id": args.id, "days": args.days, "vs_currency": args.vs, **summary}, indent=2, default=str))
        return 0
    print(f"CoinGecko chart {args.id} ({args.days}d, {args.vs})")
    print(
        f"  precio {_fmt_usd(summary['latest_price'])} ({_fmt_pct(summary['price_change_pct'])}) · "
        f"mcap {_fmt_usd(summary['latest_market_cap'])} ({_fmt_pct(summary['market_cap_change_pct'])})"
    )
    print(
        f"  volumen {_fmt_usd(summary['latest_volume'])} ({_fmt_pct(summary['volume_change_pct'])}) · "
        f"vol/mcap {_fmt(summary['volume_to_mcap'], 4)} · rango {_fmt_usd(summary['low_price'])}–{_fmt_usd(summary['high_price'])}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Datos públicos de CoinGecko para research (solo lectura).")
    sub = parser.add_subparsers(dest="command", required=True)

    global_cmd = sub.add_parser("global", help="market cap, volumen y dominancia global")
    global_cmd.add_argument("--json", action="store_true")
    global_cmd.set_defaults(func=cmd_global)

    markets = sub.add_parser("markets", help="market cap, volumen, supply y cambios por activo")
    markets.add_argument("--ids", default=None, help="lista separada por comas: bitcoin,ethereum")
    markets.add_argument("--top", type=int, default=10, help="top N por market cap (si no hay --ids)")
    markets.add_argument("--vs", default="usd")
    markets.add_argument("--json", action="store_true")
    markets.set_defaults(func=cmd_markets)

    chart = sub.add_parser("chart", help="histórico de precio, market cap y volumen")
    chart.add_argument("--id", required=True, help="id CoinGecko: bitcoin, ethereum, ...")
    chart.add_argument("--days", type=int, default=30)
    chart.add_argument("--vs", default="usd")
    chart.add_argument("--series", action="store_true", help="incluir serie downsampleada en JSON")
    chart.add_argument("--series-points", type=int, default=120)
    chart.add_argument("--json", action="store_true")
    chart.set_defaults(func=cmd_chart)

    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except CoinGeckoError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
