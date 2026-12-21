---
description: Research loop — propose, backtest and adversarially review one hypothesis
---

# Research hypothesis loop

Evaluate ONE hypothesis with the honest harness. No orders, no live changes.

1. Read `PLAN.md`, `research/trials.jsonl`, `research/reports/` and
   `docs/architecture-v2.md`.
2. Write the hypothesis card **before** running code, to
   `research/hypotheses/<slug>.md`:
   - idea and economic rationale
   - data and range
   - rules (entry, exit, sizing, filters)
   - cost assumptions (fees, slippage, funding)
   - fixed parameters and the rejection criterion
3. Implement or parameterize the strategy under `research/strategies/` with
   tests, including a no-lookahead test (scramble the future).
4. Run the walk-forward / sweep with costs and record the trial:

   ```bash
   python scripts/research_backtest.py --symbols BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT \
     --interval 1d --strategy <name> --record --verdict pending
   ```

5. Adversarial review: leakage, survivorship, parameter neighborhood (plateau
   vs spike), regimes, costs, DSR with the family trial count. Try to falsify it.
6. Write the verdict in the card (reject / iterate / promote to paper forward
   test) and update `PLAN.md` and `research/trials.jsonl`.
7. Promotion criteria: `docs/trading-modes.md` (standard and low-frequency
   profile). Never promote to live from this command.
8. Do not modify `trader.py`, `risk_engine.py` or any live keys.
