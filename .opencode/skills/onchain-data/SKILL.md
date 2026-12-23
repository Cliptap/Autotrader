---
name: onchain-data
description: "Trigger: CoinGecko, DefiLlama, market cap, volume, supply, TVL, stablecoin flows, on-chain flows. Read free public market-cap and DeFi flow data (read-only)."
license: Apache-2.0
metadata:
  author: "Cliptap"
  version: "1.0"
---

# On-chain and Market-Cap Data

## Activation Contract
Load when a task needs market cap, volume, supply or dominance (CoinGecko), or
chain/protocol TVL and stablecoin supply flows (DefiLlama). Run commands from
`cliptap-scanner/`. Use only when the question is about market-cap or DeFi flow
context, not exchange order execution.

## Hard Rules
- Read-only free public APIs: no orders, no keys required, never ask for secrets.
- `COINGECKO_API_KEY` is optional (demo key for higher rate limits); never commit it.
- TVL change includes price effects, not pure capital flows; state that caveat.
- Stablecoin supply change is a proxy for net mint/burn, not bridge transfers; CoinGecko does not provide exchange netflows.
- Live data is not reproducible by itself: save JSON snapshots for research cards.

## Decision Gates
| Need | Command |
| --- | --- |
| Global market cap, volume, dominance | `python coingecko.py global` |
| Top or selected assets market cap/supply | `python coingecko.py markets --top 10` or `--ids bitcoin,ethereum` |
| Price/mcap/volume history summary | `python coingecko.py chart --id bitcoin --days 30` |
| Chain TVL ranking | `python defillama.py chains --limit 10` |
| Chain or protocol TVL change | `python defillama.py chain --name Ethereum --days 30` or `protocol --slug aave` |
| Stablecoin supply and net flows | `python defillama.py stablecoins` or `stablecoin-flows --days 30` |

## Execution Steps
1. Check `PLAN.md` and active hypothesis cards before exploring a flows front.
2. Start broad (`global`, `chains`, `stablecoin-flows`), then drill into one chain, protocol or asset.
3. Add `--json`; use `--series` only when the analysis needs the time series.
4. Cross-check TVL against stablecoin supply and coin chart; record window lengths and timestamps.
5. Note price-effect and proxy limitations in the thesis; evaluate via hypothesis card and harness before paper.

## Output Contract
Return the commands run, scope, numbers with their window (1d/7d/30d or custom),
timestamp/source and explicit proxy caveats. Never return an order instruction.

## References
- `../../../docs/onchain-data.md` — endpoints, fields, limits.
- `../../rules/trading-rules.md` — risk policy.
