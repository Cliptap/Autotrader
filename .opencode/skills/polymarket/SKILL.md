---
name: polymarket
description: Read Polymarket public market metadata and orderbook prices directly from Polymarket APIs. Resolve markets, get outcome tokens and prices. Use for market discovery and paper analysis.
---

# Polymarket Public Data

Use this skill for Polymarket market metadata, outcome tokens, or public orderbook prices.

Important:
- Read directly from Polymarket public APIs
- Paper bets are built locally; there is no remote paper publisher

## Public Endpoints
- Gamma markets API: `https://gamma-api.polymarket.com/markets`
- CLOB orderbook API: `https://clob.polymarket.com/book`

## Resolve a Market
Use `slug`, `conditionId`, or `token_id`:

```bash
curl "https://gamma-api.polymarket.com/markets?slug=will-btc-be-above-120k-on-june-30"
curl "https://gamma-api.polymarket.com/markets?conditionId=0x1234..."
```

Read: `question`, `slug`, `outcomes`, `clobTokenIds`
Pair `outcomes[i]` with `clobTokenIds[i]` for exact outcome token.

## Get Outcome Price
```bash
curl "https://clob.polymarket.com/book?token_id=123456789"
```
Use best bid/ask for mid price.

## Recommended Agent Flow
1. Resolve market with Gamma using `slug` or `conditionId`
2. Choose outcome (Yes/No/etc.)
3. Read corresponding `token_id`
4. Query CLOB orderbook directly from Polymarket
5. Compute edge and sizing with the local helper

```bash
python polymarket.py markets --query "fed" --min-liquidity 5000
python polymarket.py book --slug <slug> --outcome Yes
python polymarket.py bet --slug <slug> --outcome Yes --prob 0.62
```

The `bet` command returns the paper payload (`market: "polymarket"`, `symbol:
<slug>`, `outcome`, `token_id`, `price`, `quantity`); record it in the journal
if you decide to take the paper position.
