#!/usr/bin/env python3
"""Sandbox smoke test for the micro-capital spot adapter (P10.6).

Exercises the CCXT Binance Spot testnet path used by ``micro_trader.MicroVenue``:
connection/clock, balance, ticker, limit order creation with clientOrderId,
visibility in open orders, cancellation, and confirmation that no order/open
balance remains changed.

This script refuses to run outside sandbox mode (``CCXT_SANDBOX=true``).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from micro_trader import MicroVenue  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test sandbox del adaptador micro spot.")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--out", default=str(ROOT / "state" / "micro_sandbox_smoke.json"))
    args = parser.parse_args()
    venue = MicroVenue(arm_live=False)
    if not venue.sandbox:
        print("error: smoke test requiere CCXT_SANDBOX=true (modo sandbox)", file=sys.stderr)
        return 2
    symbol = args.symbol.upper()
    prices = venue.prices()
    last = float(prices[symbol])
    limit_price = last * 0.95  # far enough below market to rest unfilled briefly
    qty_raw = 6.0 / limit_price  # ~$6 notional, above the $5 spot minimum
    amount_prec, price_prec = venue.market_precision(symbol)
    qty = float(venue.exchange.amount_to_precision(venue_symbol := venue.exchange.market(symbol)["symbol"], qty_raw))
    limit_price = float(venue.exchange.price_to_precision(venue_symbol, limit_price))
    client_id = f"micro-smoke-{int(time.time())}"
    balance_before = venue.balances()
    order = venue.create_limit_order(symbol, "buy", qty, limit_price, client_id)
    order_id = order.get("id")
    try:
        open_orders = venue.open_orders(symbol)
        open_seen = any(
            order_id and str(item.get("id")) == str(order_id)
            or str(item.get("clientOrderId", "")) == client_id
            for item in open_orders
        )
        by_client = venue.order_by_client_id(symbol, client_id)
        cancel = venue.cancel_order(order_id, symbol)
        open_after = venue.open_orders(symbol)
        still_open = any(
            order_id and str(item.get("id")) == str(order_id)
            or str(item.get("clientOrderId", "")) == client_id
            for item in open_after
        )
        balance_after = venue.balances()
        result = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "mode": venue.mode,
            "sandbox": venue.sandbox,
            "exchange": venue.exchange_id,
            "clock_offset_ms": venue.clock_offset_ms,
            "symbol": symbol,
            "last_price": last,
            "limit_price": limit_price,
            "qty": qty,
            "notional_usd": qty * limit_price,
            "client_order_id": client_id,
            "order_id": order_id,
            "open_seen": open_seen,
            "by_client_found": bool(by_client),
            "cancel_status": cancel.get("status") if isinstance(cancel, dict) else None,
            "still_open_after_cancel": still_open,
            "usdt_before": balance_before.get("USDT"),
            "usdt_after": balance_after.get("USDT"),
            "ok": bool(open_seen and by_client and not still_open),
        }
    finally:
        # Best effort cleanup if something failed before cancel.
        try:
            venue.cancel_order(order_id, symbol)
        except Exception:  # noqa: BLE001 - already cancelled or filled
            pass
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
