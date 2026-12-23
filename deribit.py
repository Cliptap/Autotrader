#!/usr/bin/env python3
"""Deribit public market data: options, implied volatility, DVOL, funding and basis.

Read-only public endpoints of Deribit's API v2. No API key, no account and no
order placement: this module only gathers data for research (for example,
exploring a volatility risk premium front).

Usage:
    python deribit.py options --currency BTC
    python deribit.py chain --currency BTC --expiry 2027-01-29
    python deribit.py dvol --currency BTC --days 30
    python deribit.py funding --currency BTC --days 7
    python deribit.py basis --currency BTC
    python deribit.py vrp --currency BTC --days 30
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

BASE_URL = "https://www.deribit.com/api/v2"
USER_AGENT = "autotrader-deribit/1.0"
MS_PER_DAY = 86_400_000


class DeribitError(RuntimeError):
    """Error talking to the public Deribit API."""


# ─── HTTP ─────────────────────────────────────────────
def _get_json(path: str, params: dict[str, Any] | None = None, timeout: int = 30) -> Any:
    url = f"{BASE_URL}{path}"
    if params:
        clean: dict[str, Any] = {}
        for key, value in params.items():
            if value is None:
                continue
            clean[key] = "true" if value is True else "false" if value is False else value
        url = f"{url}?{urllib.parse.urlencode(clean)}"
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = _error_body(exc)
        raise DeribitError(f"Deribit HTTP {exc.code}: {body or exc.reason}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DeribitError(f"Deribit inaccesible: {exc}") from exc
    except ValueError as exc:
        raise DeribitError("Deribit devolvió JSON inválido") from exc

    if not isinstance(payload, dict):
        raise DeribitError("respuesta inesperada de Deribit")
    if payload.get("error"):
        error = payload["error"]
        message = error.get("message") if isinstance(error, dict) else str(error)
        raise DeribitError(f"Deribit API error: {message}")
    if "result" not in payload:
        raise DeribitError("respuesta de Deribit sin result")
    return payload["result"]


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


def _expiry_date(expiration_timestamp: int) -> str:
    moment = datetime.fromtimestamp(expiration_timestamp / 1000, tz=timezone.utc)  # noqa: UP017
    return moment.strftime("%Y-%m-%d")


# ─── OPTIONS ──────────────────────────────────────────
@dataclass
class OptionQuote:
    instrument_name: str
    expiration_timestamp: int
    strike: float
    option_type: str
    mark_iv: float | None
    bid_iv: float | None
    ask_iv: float | None
    mark_price: float | None
    underlying_price: float | None
    open_interest: float
    open_interest_usd: float | None
    volume_usd: float
    contract_size: float


def parse_option_quote(instrument: dict[str, Any], summary: dict[str, Any]) -> OptionQuote:
    expiration = int(instrument.get("expiration_timestamp") or 0)
    strike = float(instrument.get("strike") or 0)
    if expiration <= 0 or strike <= 0:
        raise ValueError("instrumento de opción incompleto")
    underlying = _as_float(summary.get("underlying_price")) or _as_float(instrument.get("price_index"))
    contract_size = _as_float(instrument.get("contract_size")) or 1.0
    open_interest = _as_float(summary.get("open_interest")) or 0.0
    oi_usd = open_interest * underlying * contract_size if underlying and underlying > 0 else None
    return OptionQuote(
        instrument_name=str(instrument.get("instrument_name") or summary.get("instrument_name") or ""),
        expiration_timestamp=expiration,
        strike=strike,
        option_type=str(instrument.get("option_type") or "").lower(),
        mark_iv=_as_float(summary.get("mark_iv")),
        bid_iv=_as_float(summary.get("bid_iv")),
        ask_iv=_as_float(summary.get("ask_iv")),
        mark_price=_as_float(summary.get("mark_price")),
        underlying_price=underlying,
        open_interest=open_interest,
        open_interest_usd=oi_usd,
        volume_usd=_as_float(summary.get("volume_usd")) or 0.0,
        contract_size=contract_size,
    )


def build_quotes(instruments: list[dict[str, Any]], summaries: list[dict[str, Any]]) -> list[OptionQuote]:
    """Join active option instruments with their book summary rows."""
    by_name = {
        str(item.get("instrument_name")): item
        for item in instruments
        if isinstance(item, dict) and item.get("instrument_name")
    }
    quotes: list[OptionQuote] = []
    for summary in summaries:
        if not isinstance(summary, dict):
            continue
        instrument = by_name.get(str(summary.get("instrument_name") or ""))
        if instrument is None:
            continue
        try:
            quotes.append(parse_option_quote(instrument, summary))
        except (TypeError, ValueError):
            continue
    quotes.sort(key=lambda quote: (quote.expiration_timestamp, quote.strike, quote.option_type))
    return quotes


def fetch_options(currency: str = "BTC") -> list[OptionQuote]:
    currency = currency.upper()
    instruments = _get_json(
        "/public/get_instruments",
        {"currency": currency, "kind": "option", "expired": False},
    )
    summaries = _get_json(
        "/public/get_book_summary_by_currency",
        {"currency": currency, "kind": "option"},
    )
    return build_quotes(
        instruments if isinstance(instruments, list) else [],
        summaries if isinstance(summaries, list) else [],
    )


def _norm_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def black76_delta(
    option_type: str,
    forward: float,
    strike: float,
    iv_pct: float,
    time_years: float,
) -> float | None:
    """Approximate Black-76 delta using mark IV (pct) and time to expiry in years.

    Deribit options are inverse contracts; this delta is only used to pick
    comparable 25-delta strikes across expiries, not to price or hedge.
    """
    if forward <= 0 or strike <= 0 or iv_pct <= 0 or time_years <= 0:
        return None
    sigma = iv_pct / 100.0
    vol_sqrt = sigma * math.sqrt(time_years)
    if vol_sqrt <= 0:
        return None
    d1 = (math.log(forward / strike) + 0.5 * sigma * sigma * time_years) / vol_sqrt
    kind = option_type.strip().lower()
    if kind in ("call", "c"):
        return _norm_cdf(d1)
    if kind in ("put", "p"):
        return _norm_cdf(d1) - 1.0
    return None


def summarize_expiries(
    quotes: list[OptionQuote],
    now_ms: int | None = None,
) -> list[dict[str, Any]]:
    """Aggregate option quotes into a per-expiry IV term structure.

    For each expiry: ATM IV (mean of call/put mark IV at the strike closest to
    the underlying), 25-delta call/put IV, risk-reversal skew and open interest.
    """
    now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    grouped: dict[int, list[OptionQuote]] = {}
    for quote in quotes:
        grouped.setdefault(quote.expiration_timestamp, []).append(quote)

    rows: list[dict[str, Any]] = []
    for expiry_ms, items in sorted(grouped.items()):
        underlyings = [
            quote.underlying_price
            for quote in items
            if quote.underlying_price is not None and quote.underlying_price > 0
        ]
        underlying = statistics.median(underlyings) if underlyings else None
        dte_days = max(0.0, (expiry_ms - now_ms) / MS_PER_DAY)
        time_years = dte_days / 365.0
        valid = [quote for quote in items if quote.mark_iv is not None and quote.mark_iv > 0]

        atm_strike = None
        atm_iv = None
        call_25d_iv = None
        put_25d_iv = None
        if underlying is not None:
            strikes = sorted({quote.strike for quote in items})
            if strikes:
                atm_strike = min(strikes, key=lambda strike: (abs(strike - underlying), strike))
                atm_quotes = [
                    quote.mark_iv
                    for quote in valid
                    if abs(quote.strike - atm_strike) < 1e-9 and quote.mark_iv is not None
                ]
                if atm_quotes:
                    atm_iv = statistics.mean(atm_quotes)

            call_candidates: list[tuple[float, float]] = []
            put_candidates: list[tuple[float, float]] = []
            for quote in valid:
                delta = black76_delta(
                    quote.option_type,
                    underlying,
                    quote.strike,
                    quote.mark_iv or 0.0,
                    time_years,
                )
                if delta is None or quote.mark_iv is None:
                    continue
                if quote.option_type == "call":
                    call_candidates.append((abs(delta - 0.25), quote.mark_iv))
                elif quote.option_type == "put":
                    put_candidates.append((abs(delta + 0.25), quote.mark_iv))
            if call_candidates:
                call_25d_iv = min(call_candidates, key=lambda item: item[0])[1]
            if put_candidates:
                put_25d_iv = min(put_candidates, key=lambda item: item[0])[1]

        total_oi = sum(quote.open_interest for quote in items)
        oi_usd_values = [quote.open_interest_usd for quote in items if quote.open_interest_usd is not None]
        total_oi_usd = sum(oi_usd_values) if oi_usd_values else None
        total_volume_usd = sum(quote.volume_usd for quote in items)
        skew_25d = (
            put_25d_iv - call_25d_iv
            if put_25d_iv is not None and call_25d_iv is not None
            else None
        )
        rows.append(
            {
                "expiry": _expiry_date(expiry_ms),
                "expiration_timestamp": expiry_ms,
                "dte_days": _round(dte_days, 2),
                "underlying_price": _round(underlying, 2),
                "atm_strike": _round(atm_strike, 2),
                "atm_iv": _round(atm_iv, 2),
                "call_25d_iv": _round(call_25d_iv, 2),
                "put_25d_iv": _round(put_25d_iv, 2),
                "skew_25d": _round(skew_25d, 2),
                "open_interest": _round(total_oi, 4),
                "open_interest_usd": _round(total_oi_usd, 2),
                "volume_usd": _round(total_volume_usd, 2),
                "quotes": len(items),
            }
        )
    return rows


def filter_chain(quotes: list[OptionQuote], expiry: str) -> list[OptionQuote]:
    """Return quotes whose UTC expiry date matches ``expiry`` (YYYY-MM-DD)."""
    wanted = expiry.strip()
    return [quote for quote in quotes if _expiry_date(quote.expiration_timestamp) == wanted]


def option_quote_to_dict(quote: OptionQuote) -> dict[str, Any]:
    data = asdict(quote)
    data["expiry"] = _expiry_date(quote.expiration_timestamp)
    return data


# ─── DVOL ─────────────────────────────────────────────
def parse_dvol(raw_result: Any) -> list[dict[str, float]]:
    rows = raw_result.get("data") if isinstance(raw_result, dict) else raw_result
    points: list[dict[str, float]] = []
    for row in rows or []:
        if not isinstance(row, (list, tuple)) or len(row) < 5:
            continue
        try:
            timestamp = int(row[0])
            open_, high, low, close = (float(row[index]) for index in range(1, 5))
        except (TypeError, ValueError):
            continue
        points.append(
            {
                "timestamp": timestamp,
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
            }
        )
    points.sort(key=lambda point: point["timestamp"])
    return points


def fetch_dvol(currency: str = "BTC", days: int = 30, resolution: str = "1D") -> list[dict[str, float]]:
    end = int(time.time() * 1000)
    start = end - days * MS_PER_DAY
    raw = _get_json(
        "/public/get_volatility_index_data",
        {
            "currency": currency.upper(),
            "start_timestamp": start,
            "end_timestamp": end,
            "resolution": resolution,
        },
    )
    return parse_dvol(raw)


def summarize_dvol(points: list[dict[str, float]]) -> dict[str, Any]:
    if not points:
        return {"points": 0, "latest": None, "average": None, "min": None, "max": None, "change_pct": None}
    closes = [point["close"] for point in points]
    first, latest = closes[0], closes[-1]
    return {
        "points": len(points),
        "latest": _round(latest, 2),
        "average": _round(statistics.mean(closes), 2),
        "min": _round(min(closes), 2),
        "max": _round(max(closes), 2),
        "change_pct": _round((latest / first - 1.0) * 100.0, 2) if first else None,
        "start_timestamp": points[0]["timestamp"],
        "end_timestamp": points[-1]["timestamp"],
    }


# ─── FUNDING & BASIS ──────────────────────────────────
def parse_perp_funding(ticker: dict[str, Any]) -> dict[str, Any]:
    funding_8h = _as_float(ticker.get("funding_8h"))
    annualized = funding_8h * 3 * 365 * 100 if funding_8h is not None else None
    return {
        "instrument_name": str(ticker.get("instrument_name") or ""),
        "index_price": _as_float(ticker.get("index_price")),
        "mark_price": _as_float(ticker.get("mark_price")),
        "funding_8h": funding_8h,
        "funding_8h_pct": _round(funding_8h * 100, 6) if funding_8h is not None else None,
        "annualized_pct": _round(annualized, 2),
        "current_funding": _as_float(ticker.get("current_funding")),
        "open_interest": _as_float(ticker.get("open_interest")),
    }


def parse_funding_history(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        timestamp = row.get("timestamp")
        rate = _as_float(row.get("interest_8h"))
        if timestamp is None or rate is None:
            continue
        points.append(
            {
                "timestamp": int(timestamp),
                "funding_8h": rate,
                "index_price": _as_float(row.get("index_price")),
            }
        )
    points.sort(key=lambda point: point["timestamp"])
    return points


def summarize_funding_history(points: list[dict[str, Any]]) -> dict[str, Any]:
    if not points:
        return {"points": 0, "latest_8h": None, "average_8h": None, "average_annualized_pct": None, "positive_share": None}
    rates = [point["funding_8h"] for point in points]
    latest = rates[-1]
    average = statistics.mean(rates)
    positive_share = sum(1 for rate in rates if rate > 0) / len(rates)
    return {
        "points": len(points),
        "latest_8h": latest,
        "latest_annualized_pct": _round(latest * 3 * 365 * 100, 2),
        "average_8h": _round(average, 8),
        "average_annualized_pct": _round(average * 3 * 365 * 100, 2),
        "median_8h": _round(statistics.median(rates), 8),
        "positive_share": _round(positive_share, 4),
        "start_timestamp": points[0]["timestamp"],
        "end_timestamp": points[-1]["timestamp"],
    }


def fetch_funding_history(currency: str = "BTC", days: int = 7) -> list[dict[str, Any]]:
    currency = currency.upper()
    end = int(time.time() * 1000)
    start = end - days * MS_PER_DAY
    rows = _get_json(
        "/public/get_funding_rate_history",
        {
            "instrument_name": f"{currency}-PERPETUAL",
            "start_timestamp": start,
            "end_timestamp": end,
        },
    )
    return parse_funding_history(rows if isinstance(rows, list) else [])


def fetch_funding(currency: str = "BTC", days: int = 7) -> dict[str, Any]:
    currency = currency.upper()
    ticker = _get_json("/public/ticker", {"instrument_name": f"{currency}-PERPETUAL"})
    history = fetch_funding_history(currency, days=days)
    return {
        "currency": currency,
        "days": days,
        "perp": parse_perp_funding(ticker if isinstance(ticker, dict) else {}),
        "history": summarize_funding_history(history),
    }


def parse_basis(
    instruments: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
    index_price: float,
    now_ms: int | None = None,
) -> dict[str, Any]:
    """Compute annualized basis of dated futures vs the index price."""
    now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    marks = {
        str(row.get("instrument_name")): _as_float(row.get("mark_price"))
        for row in summaries
        if isinstance(row, dict)
    }
    contracts: list[dict[str, Any]] = []
    for instrument in instruments:
        if not isinstance(instrument, dict):
            continue
        name = str(instrument.get("instrument_name") or "")
        if not name or instrument.get("settlement_period") == "perpetual" or name.endswith("-PERPETUAL"):
            continue
        try:
            expiration = int(instrument.get("expiration_timestamp") or 0)
        except (TypeError, ValueError):
            continue
        if expiration <= 0:
            continue
        dte_days = (expiration - now_ms) / MS_PER_DAY
        if dte_days <= 0:
            continue
        mark = marks.get(name)
        if mark is None or mark <= 0 or index_price <= 0:
            continue
        basis_pct = (mark / index_price - 1.0) * 100.0
        contracts.append(
            {
                "instrument_name": name,
                "expiration_timestamp": expiration,
                "expiry": _expiry_date(expiration),
                "dte_days": _round(dte_days, 2),
                "mark_price": _round(mark, 2),
                "basis_pct": _round(basis_pct, 4),
                "annualized_pct": _round(basis_pct * 365.0 / dte_days, 2),
            }
        )
    contracts.sort(key=lambda contract: contract["expiration_timestamp"])
    return {"index_price": _round(index_price, 2), "contracts": contracts}


def fetch_basis(currency: str = "BTC") -> dict[str, Any]:
    currency = currency.upper()
    index_result = _get_json("/public/get_index_price", {"index_name": f"{currency.lower()}_usd"})
    index_price = _as_float((index_result or {}).get("index_price")) if isinstance(index_result, dict) else None
    if index_price is None or index_price <= 0:
        raise DeribitError(f"sin index_price para {currency}")
    instruments = _get_json(
        "/public/get_instruments",
        {"currency": currency, "kind": "future", "expired": False},
    )
    summaries = _get_json(
        "/public/get_book_summary_by_currency",
        {"currency": currency, "kind": "future"},
    )
    result = parse_basis(
        instruments if isinstance(instruments, list) else [],
        summaries if isinstance(summaries, list) else [],
        index_price,
    )
    return {"currency": currency, **result}


# ─── VOL RISK PREMIUM ─────────────────────────────────
def parse_chart_closes(raw: Any) -> list[dict[str, float]]:
    if not isinstance(raw, dict):
        return []
    ticks = raw.get("ticks") or []
    closes = raw.get("close") or []
    points: list[dict[str, float]] = []
    for timestamp, close in zip(ticks, closes):
        try:
            points.append({"timestamp": int(timestamp), "close": float(close)})
        except (TypeError, ValueError):
            continue
    points.sort(key=lambda point: point["timestamp"])
    return points


def fetch_chart_closes(currency: str = "BTC", days: int = 30, resolution: str = "1D") -> list[dict[str, float]]:
    end = int(time.time() * 1000)
    start = end - (days + 2) * MS_PER_DAY
    raw = _get_json(
        "/public/get_tradingview_chart_data",
        {
            "instrument_name": f"{currency.upper()}-PERPETUAL",
            "start_timestamp": start,
            "end_timestamp": end,
            "resolution": resolution,
        },
    )
    return parse_chart_closes(raw)


def realized_volatility(closes: list[float], periods_per_year: float = 365.0) -> float | None:
    """Annualized close-to-close realized volatility in percent."""
    clean = [float(close) for close in closes if close is not None and close > 0]
    if len(clean) < 3:
        return None
    returns = [math.log(clean[index] / clean[index - 1]) for index in range(1, len(clean))]
    if len(returns) < 2:
        return None
    return statistics.stdev(returns) * math.sqrt(periods_per_year) * 100.0


def summarize_vrp(
    dvol_points: list[dict[str, float]],
    price_points: list[dict[str, float]],
    days: int = 30,
) -> dict[str, Any]:
    dvol_closes = [point["close"] for point in dvol_points][-days:] if dvol_points else []
    price_closes = [point["close"] for point in price_points][-(days + 1):] if price_points else []
    rv = realized_volatility(price_closes)
    if not dvol_closes or rv is None:
        return {
            "days": days,
            "dvol_latest": None,
            "dvol_average": None,
            "realized_vol": None,
            "vrp_points": None,
            "vrp_average_points": None,
            "vrp_ratio": None,
            "observations": min(len(dvol_closes), max(0, len(price_closes) - 1)),
        }
    dvol_latest = dvol_closes[-1]
    dvol_average = statistics.mean(dvol_closes)
    return {
        "days": days,
        "dvol_latest": _round(dvol_latest, 2),
        "dvol_average": _round(dvol_average, 2),
        "realized_vol": _round(rv, 2),
        "vrp_points": _round(dvol_latest - rv, 2),
        "vrp_average_points": _round(dvol_average - rv, 2),
        "vrp_ratio": _round(dvol_latest / rv, 3) if rv > 0 else None,
        "observations": min(len(dvol_closes), max(0, len(price_closes) - 1)),
    }


def fetch_vrp(currency: str = "BTC", days: int = 30) -> dict[str, Any]:
    currency = currency.upper()
    dvol_points = fetch_dvol(currency, days=days)
    price_points = fetch_chart_closes(currency, days=days)
    return {
        "currency": currency,
        "method": "dvol_close_vs_trailing_realized_vol",
        **summarize_vrp(dvol_points, price_points, days=days),
    }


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
    if abs(number) >= 1e9:
        return f"${number / 1e9:.2f}B"
    if abs(number) >= 1e6:
        return f"${number / 1e6:.2f}M"
    if abs(number) >= 1e3:
        return f"${number / 1e3:.1f}K"
    return f"${number:,.0f}"


def cmd_options(args: argparse.Namespace) -> int:
    quotes = fetch_options(args.currency)
    if args.expiry:
        quotes = filter_chain(quotes, args.expiry)
    rows = summarize_expiries(quotes)
    if args.limit:
        rows = rows[: args.limit]
    if args.json:
        print(json.dumps({"currency": args.currency.upper(), "expiries": rows}, indent=2, default=str))
        return 0
    if not rows:
        print("sin opciones que cumplan el filtro")
        return 0
    print(f"Deribit {args.currency.upper()} options · IV anualizada (%)")
    print(
        f"{'expiry':<12} {'dte':>6} {'underly':>10} {'ATM K':>10} "
        f"{'ATM IV':>7} {'25dC':>7} {'25dP':>7} {'skew':>7} {'OI USD':>10} {'vol USD':>10}"
    )
    print("-" * 102)
    for row in rows:
        print(
            f"{row['expiry']:<12} {row['dte_days']:>6.1f} {_fmt(row['underlying_price']):>10} "
            f"{_fmt(row['atm_strike'], 0):>10} {_fmt(row['atm_iv'], 1):>7} "
            f"{_fmt(row['call_25d_iv'], 1):>7} {_fmt(row['put_25d_iv'], 1):>7} "
            f"{_fmt(row['skew_25d'], 1):>7} {_fmt_usd(row['open_interest_usd']):>10} "
            f"{_fmt_usd(row['volume_usd']):>10}"
        )
    return 0


def cmd_chain(args: argparse.Namespace) -> int:
    quotes = filter_chain(fetch_options(args.currency), args.expiry)
    if args.json:
        print(
            json.dumps(
                {
                    "currency": args.currency.upper(),
                    "expiry": args.expiry,
                    "quotes": [option_quote_to_dict(quote) for quote in quotes],
                },
                indent=2,
                default=str,
            )
        )
        return 0
    if not quotes:
        print(f"sin opciones para {args.expiry} (fechas disponibles: usa `options`)")
        return 0
    print(f"Deribit {args.currency.upper()} chain · expiry {args.expiry}")
    print(f"{'strike':>10} {'type':<5} {'mark_iv':>8} {'bid_iv':>8} {'ask_iv':>8} {'mark':>10} {'OI':>10} {'vol USD':>10}")
    print("-" * 82)
    for quote in sorted(quotes, key=lambda item: (item.strike, item.option_type)):
        print(
            f"{quote.strike:>10,.0f} {quote.option_type:<5} {_fmt(quote.mark_iv, 1):>8} "
            f"{_fmt(quote.bid_iv, 1):>8} {_fmt(quote.ask_iv, 1):>8} {_fmt(quote.mark_price, 6):>10} "
            f"{_fmt(quote.open_interest, 1):>10} {_fmt_usd(quote.volume_usd):>10}"
        )
    return 0


def cmd_dvol(args: argparse.Namespace) -> int:
    points = fetch_dvol(args.currency, days=args.days, resolution=args.resolution)
    summary = {"currency": args.currency.upper(), "days": args.days, **summarize_dvol(points)}
    if args.json:
        if args.series:
            summary["series"] = points
        print(json.dumps(summary, indent=2, default=str))
        return 0
    print(f"Deribit {args.currency.upper()} DVOL ({args.days}d, {summary['points']} puntos)")
    print(
        f"  último {_fmt(summary['latest'], 2)} · promedio {_fmt(summary['average'], 2)} · "
        f"rango {_fmt(summary['min'], 2)}–{_fmt(summary['max'], 2)} · "
        f"cambio {_fmt(summary['change_pct'], 2)}%"
    )
    return 0


def cmd_funding(args: argparse.Namespace) -> int:
    data = fetch_funding(args.currency, days=args.days)
    if args.json:
        print(json.dumps(data, indent=2, default=str))
        return 0
    perp = data["perp"]
    history = data["history"]
    print(f"Deribit {data['currency']} perpetual funding")
    print(
        f"  funding_8h {_fmt(perp['funding_8h'], 8)} ({_fmt(perp['funding_8h_pct'], 4)}% / 8h) · "
        f"anualizado {_fmt(perp['annualized_pct'], 2)}% · mark {_fmt(perp['mark_price'], 2)} · "
        f"index {_fmt(perp['index_price'], 2)}"
    )
    print(
        f"  {data['days']}d: promedio {_fmt(history['average_annualized_pct'], 2)}% anualizado · "
        f"último {_fmt(history['latest_annualized_pct'], 2)}% · "
        f"{_fmt((history['positive_share'] or 0) * 100, 1)}% muestras positivas ({history['points']} puntos)"
    )
    return 0


def cmd_basis(args: argparse.Namespace) -> int:
    data = fetch_basis(args.currency)
    if args.json:
        print(json.dumps(data, indent=2, default=str))
        return 0
    print(f"Deribit {data['currency']} futures basis · index {_fmt(data['index_price'], 2)}")
    print(f"{'expiry':<12} {'dte':>7} {'mark':>12} {'basis %':>9} {'anual %':>9}  instrument")
    print("-" * 72)
    for contract in data["contracts"]:
        print(
            f"{contract['expiry']:<12} {contract['dte_days']:>7.1f} {_fmt(contract['mark_price']):>12} "
            f"{_fmt(contract['basis_pct'], 3):>9} {_fmt(contract['annualized_pct'], 2):>9}  "
            f"{contract['instrument_name']}"
        )
    return 0


def cmd_vrp(args: argparse.Namespace) -> int:
    data = fetch_vrp(args.currency, days=args.days)
    if args.json:
        print(json.dumps(data, indent=2, default=str))
        return 0
    print(f"Deribit {data['currency']} VRP proxy ({data['days']}d)")
    print(
        f"  DVOL último {_fmt(data['dvol_latest'], 2)} · promedio {_fmt(data['dvol_average'], 2)} · "
        f"RV realizada {_fmt(data['realized_vol'], 2)} · "
        f"VRP {_fmt(data['vrp_points'], 2)} pts (ratio {_fmt(data['vrp_ratio'], 3)})"
    )
    print("  nota: DVOL es un índice de IV a 30d; la RV es trailing. No es PnL de una estrategia.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Datos públicos de Deribit para research (solo lectura).")
    sub = parser.add_subparsers(dest="command", required=True)

    options = sub.add_parser("options", help="term structure de IV por expiry")
    options.add_argument("--currency", default="BTC")
    options.add_argument("--expiry", default=None, help="filtrar por fecha UTC YYYY-MM-DD")
    options.add_argument("--limit", type=int, default=None, help="primeros N expiries")
    options.add_argument("--json", action="store_true")
    options.set_defaults(func=cmd_options)

    chain = sub.add_parser("chain", help="cadena de opciones de un expiry")
    chain.add_argument("--currency", default="BTC")
    chain.add_argument("--expiry", required=True, help="fecha UTC YYYY-MM-DD")
    chain.add_argument("--json", action="store_true")
    chain.set_defaults(func=cmd_chain)

    dvol = sub.add_parser("dvol", help="índice de volatilidad implícita DVOL")
    dvol.add_argument("--currency", default="BTC")
    dvol.add_argument("--days", type=int, default=30)
    dvol.add_argument("--resolution", default="1D", help="1, 60, 1D, ...")
    dvol.add_argument("--series", action="store_true", help="incluir serie en JSON")
    dvol.add_argument("--json", action="store_true")
    dvol.set_defaults(func=cmd_dvol)

    funding = sub.add_parser("funding", help="funding del perpetuo")
    funding.add_argument("--currency", default="BTC")
    funding.add_argument("--days", type=int, default=7)
    funding.add_argument("--json", action="store_true")
    funding.set_defaults(func=cmd_funding)

    basis = sub.add_parser("basis", help="basis anualizado de futuros con vencimiento")
    basis.add_argument("--currency", default="BTC")
    basis.add_argument("--json", action="store_true")
    basis.set_defaults(func=cmd_basis)

    vrp = sub.add_parser("vrp", help="proxy DVOL vs volatilidad realizada")
    vrp.add_argument("--currency", default="BTC")
    vrp.add_argument("--days", type=int, default=30)
    vrp.add_argument("--json", action="store_true")
    vrp.set_defaults(func=cmd_vrp)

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
    except DeribitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
