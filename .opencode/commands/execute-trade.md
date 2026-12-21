---
description: Execute a trade in the local paper book and optionally mirror it
---

# Execute trade

Registers a paper trade in the local PaperVenue/journal and, only when the mode
allows it and the user confirms, mirrors the operation on the broker.

## Prerequisites

- Load the `ccxt-mcp` or `alpaca-mcp` skill for execution.
- `python scripts/preflight.py` passes.
- `python scripts/reconcile.py` is clean.
- The trading mode is known: `paper`, `crypto-sandbox`, `crypto-live`,
  `stocks-paper` or `stocks-live`.

## Steps

1. Confirm market context (read `data/history/`, `state/events.jsonl` and
   `python scripts/social_feeds.py compare`).
2. Write the thesis: entry, stop, target, invalidation evidence.
3. Size the position with the risk budget, never by feel:

   ```bash
   python scripts/position_size.py --equity <equity> --risk-pct 0.5 \
     --entry <entry> --stop <stop> --target <target>
   ```

   Reject the trade if R:R < 2 or the risk exceeds 2% of equity.
4. Register the paper operation locally:
   - `state/paper.json` positions are created/updated by `trader.py` or the
     `PaperVenue` class; stops and targets are mandatory.
   - The closed trade goes to `state/trades.csv` (journal).

5. Mirror on the broker only if the mode is live AND the user confirmed:
   - crypto: `exchange_info()` → `create_order()` → `get_open_orders()`
   - stocks: `get_clock()` → `place_stock_order()` (prefer bracket orders)
   - on timeout: `reconcile_order(client_order_id, symbol)` before any retry
6. Register the position in the risk engine (required when the venue holds a
   real or sandbox position):

   ```bash
   python risk_engine.py plan add --symbol <SYMBOL> --venue ccxt|alpaca \
     --market crypto|us-stock --side long|short --qty <qty> \
     --entry <entry> --stop <stop> --target <target> --equity <equity>
   ```

   Without a plan there is no automatic stop. Never skip this step.
7. Regenerate the dashboard:
   `python scripts/metrics.py dashboard --out .opencode/knowledge/DASHBOARD.md`
8. If a real session was armed, call `disarm_live_session()` when done.

## Parameters

Ask the user for:

- market: crypto, us-stock, polymarket
- symbol: BTC, ETH, NVDA, ...
- action: buy, sell, short, cover
- price (0 = current market price)
- quantity or risk budget
