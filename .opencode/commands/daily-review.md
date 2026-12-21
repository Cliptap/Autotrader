---
description: Daily review from the deterministic brief (no orders)
---

# Daily review

1. Regenerate the brief: `python scripts/daily_brief.py`.
2. Read `.opencode/knowledge/DAILY_BRIEF.md`, `.opencode/knowledge/DASHBOARD.md`
   and the last `SESSION_HANDOFF.md`.
3. If any circuit breaker is active, do not propose new entries.
4. Summarize: equity, open positions, journal verdict, last actions, risks.
5. Write the handoff for the next session.
6. Do not place orders: `trader.py` acts on rules and `risk_engine.py` protects
   stops. You only research and report.
