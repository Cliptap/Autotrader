---
description: Run the daily trading analysis cycle without executing orders
---

# Trading daily routine

Full read-only analysis cycle. No orders are placed in this command.

## Steps

1. Read the daily brief: `python scripts/daily_brief.py` and
   `.opencode/knowledge/DAILY_BRIEF.md`.
2. Refresh market context:
   - social feeds: `python scripts/social_feeds.py fetch --source all --limit 25`
     and `python scripts/social_feeds.py compare`
   - research data: `data/history/` (klines, funding, F&G)
   - local events: `python events.py stats`
3. Read account and risk state:
   - `state/paper.json` (local PaperVenue)
   - `state/positions.json` (risk plans)
   - `python scripts/reconcile.py`
   - kill switch: check `state/HALT` and `TRADING_HALTED` (also reported by
     `python scripts/preflight.py --offline`); report active/clear status
4. Compare yesterday's predictions with what actually happened.
5. Report:
   - portfolio status: equity, exposure, PnL, stale or unprotected positions
   - kill switch: `HALT` active (reason) or clear; never clear it from this scan
   - market regime: bullish / bearish / neutral, with evidence
   - top 3 opportunities with thesis, stop, target and R:R
   - positions that need action (stop breached, thesis invalidated)
6. Stop there. Execution requires `/execute-trade` and explicit confirmation.
