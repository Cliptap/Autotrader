---
name: deribit-public
description: "Trigger: Deribit options, implied volatility, DVOL, funding, basis, skew, vol risk premium. Read public Deribit market data (read-only)."
license: Apache-2.0
metadata:
  author: "Cliptap"
  version: "1.0"
---

# Deribit Public Data

## Activation Contract
Load when a task needs crypto options data, implied-volatility term structure or
skew, DVOL, perpetual funding, futures basis, or a volatility risk premium
proxy. Run commands from `cliptap-scanner/`.

## Hard Rules
- Read-only public API: never place, modify or cancel orders, and never ask for keys.
- Data access does not authorize trading; follow `.opencode/rules/trading-rules.md` and keep paper first.
- Treat `vrp` as an exploratory proxy (DVOL 30d vs trailing realized vol), not strategy PnL.
- The free public API has no full historical option chain; save JSON snapshots if research must be reproducible.

## Decision Gates
| Need | Command |
| --- | --- |
| IV term structure, skew, OI by expiry | `python deribit.py options --currency BTC` |
| Option chain for one expiry | `python deribit.py chain --currency BTC --expiry YYYY-MM-DD` |
| DVOL level or history | `python deribit.py dvol --currency BTC --days 30` |
| Perp funding now and history | `python deribit.py funding --currency BTC --days 7` |
| Annualized futures basis | `python deribit.py basis --currency BTC` |
| DVOL vs realized vol proxy | `python deribit.py vrp --currency BTC --days 30` |

## Execution Steps
1. Check `PLAN.md` and active hypothesis cards before exploring.
2. Run the smallest command above; add `--json` when feeding calculations.
3. Verify units: `mark_iv` is annualized %, `funding_8h` is a fraction per 8h, basis is simple 365/dte annualized.
4. Record exact values, timestamp and caveats; do not hide contract or proxy limitations.
5. To promote an idea, write a hypothesis card and evaluate it with the research harness and paper flow.

## Output Contract
Return the command run, key numbers (expiry/ATM IV/skew/OI, funding/basis/VRP),
timestamp/source and explicit caveats. Never return an order instruction.

## References
- `../../../docs/deribit.md` — endpoints, formulas, limits.
- `../../rules/trading-rules.md` — risk policy.
