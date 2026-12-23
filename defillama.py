#!/usr/bin/env python3
"""DefiLlama free API: chain/protocol TVL and stablecoin supply flows.

Read-only public endpoints (api.llama.fi and stablecoins.llama.fi). No API key
needed; free hosts are rate limited and ignore keys (see docs/onchain-data.md).

Usage:
    python defillama.py chains --limit 10
    python defillama.py chain --name Ethereum --days 30
    python defillama.py protocol --slug aave --days 30
    python defillama.py stablecoins --limit 10
    python defillama.py stablecoin-flows --days 30
    python defillama.py stablecoin-flows --chain Ethereum --days 30
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

API_BASE = "https://api.llama.fi"
STABLECOIN_BASE = "https://stablecoins.llama.fi"
USER_AGENT = "autotrader-defillama/1.0"
SECONDS_PER_DAY = 86_400


class DefiLlamaError(RuntimeError):
    """Error talking to the free DefiLlama API."""


# ─── HTTP ─────────────────────────────────────────────
def _get_json(url: str, params: dict[str, Any] | None = None, timeout: int = 60, retries: int = 2) -> Any:
    if params:
        clean = {key: value for key, value in params.items() if value is not None}
        url = f"{url}?{urllib.parse.urlencode(clean)}"
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
    }
    request = urllib.request.Request(url, headers=headers)

    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
                if (response.headers.get("Content-Encoding") or "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = _error_body(exc)
            if exc.code == 429:
                last_error = DefiLlamaError("DefiLlama rate limit (HTTP 429); reintentar más tarde")
            else:
                last_error = DefiLlamaError(f"DefiLlama HTTP {exc.code}: {body or exc.reason}")
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise last_error from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = DefiLlamaError(f"DefiLlama inaccesible: {exc}")
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise last_error from exc
        except (ValueError, gzip.BadGzipFile) as exc:
            raise DefiLlamaError("DefiLlama devolvió JSON inválido") from exc
    raise last_error or DefiLlamaError("DefiLlama falló sin detalle")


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


def _as_timestamp(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


# ─── TVL ──────────────────────────────────────────────
def parse_chains(raw: list[dict[str, Any]], limit: int | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        tvl = _as_float(item.get("tvl"))
        if tvl is None or tvl <= 0:
            continue
        rows.append(
            {
                "name": str(item.get("name") or ""),
                "tvl": tvl,
                "token_symbol": item.get("tokenSymbol") or item.get("token_symbol"),
                "gecko_id": item.get("gecko_id"),
            }
        )
    rows.sort(key=lambda row: row["tvl"], reverse=True)
    return rows[:limit] if limit else rows


def fetch_chains() -> list[dict[str, Any]]:
    raw = _get_json(f"{API_BASE}/chains")
    return raw if isinstance(raw, list) else []


def _history_points(rows: Any, value_key: str, output_key: str = "tvl") -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    for item in rows or []:
        if not isinstance(item, dict):
            continue
        timestamp = _as_timestamp(item.get("date"))
        value = _as_float(item.get(value_key))
        if timestamp is None or value is None:
            continue
        points.append({"timestamp": timestamp, output_key: value})
    deduped = {point["timestamp"]: point for point in points}
    return [deduped[key] for key in sorted(deduped)]


def parse_protocol(raw: dict[str, Any]) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    history = _history_points(data.get("tvl"), "totalLiquidityUSD", "tvl")
    return {
        "name": str(data.get("name") or ""),
        "slug": str(data.get("slug") or data.get("id") or ""),
        "category": data.get("category"),
        "chains": data.get("chains") or [],
        "market_cap_usd": _as_float(data.get("mcap")),
        "history": history,
    }


def fetch_protocol(slug: str) -> dict[str, Any]:
    raw = _get_json(f"{API_BASE}/protocol/{urllib.parse.quote(slug)}")
    return parse_protocol(raw if isinstance(raw, dict) else {})


def parse_chain_history(raw: Any) -> list[dict[str, Any]]:
    return _history_points(raw, "tvl", "tvl")


def fetch_chain_history(chain: str) -> list[dict[str, Any]]:
    raw = _get_json(f"{API_BASE}/v2/historicalChainTvl/{urllib.parse.quote(chain)}")
    return parse_chain_history(raw)


def _change_over(series: list[dict[str, Any]], value_key: str, days: int) -> dict[str, Any]:
    latest = series[-1]
    latest_ts = latest["timestamp"]
    latest_value = latest[value_key]
    target = latest_ts - days * SECONDS_PER_DAY
    past = None
    for point in series:
        if point["timestamp"] <= target:
            past = point
        else:
            break
    covered = past is not None
    if past is None:
        past = series[0]
    past_value = past[value_key]
    change = latest_value - past_value
    pct = change / past_value * 100.0 if past_value else None
    return {
        "days": days,
        "past_timestamp": past["timestamp"],
        "past_value": past_value,
        "change_usd": change,
        "change_pct": _round(pct, 4),
        "covered": covered,
    }


def series_summary(
    history: list[dict[str, Any]],
    value_key: str = "tvl",
    periods: tuple[int, ...] = (1, 7, 30),
    window_days: int = 30,
) -> dict[str, Any]:
    """Summarize a timestamp-sorted series with changes over fixed periods."""
    if not history:
        return {"points": 0, "latest_timestamp": None, "latest_value": None, "changes": {}}
    series = sorted(history, key=lambda point: point["timestamp"])
    wanted = sorted(set(periods) | {window_days})
    changes = {f"{days}d": _change_over(series, value_key, days) for days in wanted}
    return {
        "points": len(series),
        "start_timestamp": series[0]["timestamp"],
        "end_timestamp": series[-1]["timestamp"],
        "latest_timestamp": series[-1]["timestamp"],
        "latest_value": series[-1][value_key],
        "changes": changes,
    }


def downsample_points(series: list[dict[str, Any]], max_points: int = 120) -> list[dict[str, Any]]:
    if max_points <= 0 or len(series) <= max_points:
        return series
    if max_points == 1:
        return [series[-1]]
    step = (len(series) - 1) / (max_points - 1)
    indices = sorted({round(index * step) for index in range(max_points)})
    return [series[index] for index in indices if 0 <= index < len(series)]


# ─── STABLECOINS ──────────────────────────────────────
def parse_stablecoin_assets(raw: dict[str, Any]) -> list[dict[str, Any]]:
    data = raw if isinstance(raw, dict) else {}
    assets: list[dict[str, Any]] = []
    for item in data.get("peggedAssets") or []:
        if not isinstance(item, dict):
            continue
        peg_type = str(item.get("pegType") or "")
        circulating_map = item.get("circulating") if isinstance(item.get("circulating"), dict) else {}
        circulating = _as_float(circulating_map.get(peg_type)) or 0.0
        price = _as_float(item.get("price"))
        if price is not None:
            usd = circulating * price
        elif peg_type == "peggedUSD":
            usd = circulating
        else:
            usd = None
        assets.append(
            {
                "id": item.get("id"),
                "name": str(item.get("name") or ""),
                "symbol": str(item.get("symbol") or ""),
                "peg_type": peg_type,
                "circulating": circulating,
                "price": price,
                "usd": usd,
            }
        )
    assets.sort(key=lambda asset: asset["usd"] if asset["usd"] is not None else 0.0, reverse=True)
    return assets


def fetch_stablecoin_assets() -> list[dict[str, Any]]:
    raw = _get_json(f"{STABLECOIN_BASE}/stablecoins", {"includePrices": "true"})
    return parse_stablecoin_assets(raw if isinstance(raw, dict) else {})


def parse_stablecoin_series(raw: Any) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        timestamp = _as_timestamp(item.get("date"))
        if timestamp is None:
            continue
        total: float | None = None
        usd_map = item.get("totalCirculatingUSD")
        if isinstance(usd_map, dict):
            values = [
                float(value)
                for value in usd_map.values()
                if isinstance(value, (int, float)) and value is not None
            ]
            if values:
                total = sum(values)
        if total is None:
            circulating = item.get("totalCirculating")
            if isinstance(circulating, dict):
                total = _as_float(circulating.get("peggedUSD"))
            else:
                total = _as_float(circulating)
        if total is None:
            continue
        points.append({"timestamp": timestamp, "total_usd": total})
    deduped = {point["timestamp"]: point for point in points}
    return [deduped[key] for key in sorted(deduped)]


def fetch_stablecoin_series(chain: str | None = None) -> list[dict[str, Any]]:
    if chain:
        url = f"{STABLECOIN_BASE}/stablecoincharts/{urllib.parse.quote(chain)}"
    else:
        url = f"{STABLECOIN_BASE}/stablecoincharts/all"
    return parse_stablecoin_series(_get_json(url))


# ─── CLI ──────────────────────────────────────────────
def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, (int, float)):
        return f"{value:,.{digits}f}"
    return str(value)


def _fmt_usd(value: Any) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    sign = "-" if number < 0 else ""
    number = abs(number)
    if number >= 1e12:
        return f"{sign}${number / 1e12:.2f}T"
    if number >= 1e9:
        return f"{sign}${number / 1e9:.2f}B"
    if number >= 1e6:
        return f"{sign}${number / 1e6:.2f}M"
    if number >= 1e3:
        return f"{sign}${number / 1e3:.1f}K"
    return f"{sign}${number:,.0f}"


def _fmt_pct(value: Any) -> str:
    return "—" if value is None else f"{value:+.2f}%"


def _print_changes(changes: dict[str, Any], keys: tuple[str, ...]) -> None:
    parts = []
    seen: set[str] = set()
    for key in keys:
        if key in seen:
            continue
        seen.add(key)
        item = changes.get(key)
        if not item:
            continue
        suffix = "" if item["covered"] else "*"
        parts.append(f"{key} {_fmt_usd(item['change_usd'])} ({_fmt_pct(item['change_pct'])}){suffix}")
    if parts:
        print("  cambios: " + " · ".join(parts))


def cmd_chains(args: argparse.Namespace) -> int:
    rows = parse_chains(fetch_chains(), limit=args.limit)
    if args.json:
        print(json.dumps(rows, indent=2, default=str))
        return 0
    if not rows:
        print("sin cadenas con TVL")
        return 0
    print("DefiLlama chains by TVL")
    print(f"{'#':>3} {'tvl':>12} {'token':<8} name")
    print("-" * 52)
    for index, row in enumerate(rows, start=1):
        token = row["token_symbol"] or "—"
        print(f"{index:>3} {_fmt_usd(row['tvl']):>12} {token:<8} {row['name']}")
    return 0


def cmd_chain(args: argparse.Namespace) -> int:
    history = fetch_chain_history(args.name)
    summary = series_summary(history, value_key="tvl", window_days=args.days)
    result = {"chain": args.name, "days": args.days, **summary}
    if args.series:
        result["series"] = downsample_points(history, max_points=args.series_points)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0
    print(f"DefiLlama chain {args.name} · TVL {_fmt_usd(summary['latest_value'])} ({summary['points']} puntos)")
    _print_changes(summary["changes"], ("1d", "7d", "30d", f"{args.days}d"))
    return 0


def cmd_protocol(args: argparse.Namespace) -> int:
    protocol = fetch_protocol(args.slug)
    summary = series_summary(protocol["history"], value_key="tvl", window_days=args.days)
    result = {
        "name": protocol["name"],
        "slug": protocol["slug"],
        "category": protocol["category"],
        "chains": protocol["chains"],
        "market_cap_usd": protocol["market_cap_usd"],
        "days": args.days,
        **summary,
    }
    if args.series:
        result["series"] = downsample_points(protocol["history"], max_points=args.series_points)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0
    print(
        f"DefiLlama protocol {protocol['name'] or args.slug} · "
        f"TVL {_fmt_usd(summary['latest_value'])} · categoría {protocol['category'] or '—'} "
        f"· mcap {_fmt_usd(protocol['market_cap_usd'])}"
    )
    _print_changes(summary["changes"], ("1d", "7d", "30d", f"{args.days}d"))
    return 0


def cmd_stablecoins(args: argparse.Namespace) -> int:
    assets = fetch_stablecoin_assets()
    top = assets[: args.limit] if args.limit else assets
    total_known = sum(asset["usd"] for asset in assets if asset["usd"] is not None)
    result = {"count": len(assets), "total_usd_known": total_known, "top": top}
    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0
    print(f"DefiLlama stablecoins · {len(assets)} activos · total valuado {_fmt_usd(total_known)}")
    print(f"{'#':>3} {'symbol':<8} {'usd':>12} {'circulating':>16} {'peg':<12} name")
    print("-" * 72)
    for index, asset in enumerate(top, start=1):
        print(
            f"{index:>3} {asset['symbol']:<8} {_fmt_usd(asset['usd']):>12} "
            f"{_fmt(asset['circulating'], 0):>16} {asset['peg_type']:<12} {asset['name']}"
        )
    return 0


def cmd_stablecoin_flows(args: argparse.Namespace) -> int:
    series = fetch_stablecoin_series(chain=args.chain)
    summary = series_summary(series, value_key="total_usd", window_days=args.days)
    result = {"chain": args.chain or "all", "days": args.days, **summary}
    if args.series:
        result["series"] = downsample_points(series, max_points=args.series_points)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0
    scope = args.chain or "all chains"
    print(
        f"DefiLlama stablecoin supply flows · {scope} · "
        f"{_fmt_usd(summary['latest_value'])} ({summary['points']} puntos)"
    )
    _print_changes(summary["changes"], ("1d", "7d", "30d", f"{args.days}d"))
    print("  proxy: cambio de supply ≈ mint/burn neto; no distingue transfers entre chains.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Datos públicos de DefiLlama para research (solo lectura).")
    sub = parser.add_subparsers(dest="command", required=True)

    chains = sub.add_parser("chains", help="TVL actual por cadena")
    chains.add_argument("--limit", type=int, default=15)
    chains.add_argument("--json", action="store_true")
    chains.set_defaults(func=cmd_chains)

    chain = sub.add_parser("chain", help="histórico de TVL de una cadena")
    chain.add_argument("--name", required=True, help="Ethereum, Solana, Arbitrum, ...")
    chain.add_argument("--days", type=int, default=30)
    chain.add_argument("--series", action="store_true")
    chain.add_argument("--series-points", type=int, default=120)
    chain.add_argument("--json", action="store_true")
    chain.set_defaults(func=cmd_chain)

    protocol = sub.add_parser("protocol", help="TVL actual e histórico de un protocolo")
    protocol.add_argument("--slug", required=True, help="slug DefiLlama: aave, uniswap, lido, ...")
    protocol.add_argument("--days", type=int, default=30)
    protocol.add_argument("--series", action="store_true")
    protocol.add_argument("--series-points", type=int, default=120)
    protocol.add_argument("--json", action="store_true")
    protocol.set_defaults(func=cmd_protocol)

    stablecoins = sub.add_parser("stablecoins", help="stablecoins actuales por tamaño")
    stablecoins.add_argument("--limit", type=int, default=15)
    stablecoins.add_argument("--json", action="store_true")
    stablecoins.set_defaults(func=cmd_stablecoins)

    flows = sub.add_parser("stablecoin-flows", help="flujos de supply de stablecoins (total o por cadena)")
    flows.add_argument("--chain", default=None)
    flows.add_argument("--days", type=int, default=30)
    flows.add_argument("--series", action="store_true")
    flows.add_argument("--series-points", type=int, default=120)
    flows.add_argument("--json", action="store_true")
    flows.set_defaults(func=cmd_stablecoin_flows)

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
    except DefiLlamaError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
