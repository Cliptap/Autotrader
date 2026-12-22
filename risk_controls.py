"""Deterministic circuit breakers for autonomous trading.

These checks live outside the LLM and block new entries when:
- the HALT file exists (manual or automatic kill switch),
- the daily loss limit is breached,
- the drawdown breaker is triggered,
- the journal shows a losing streak.
"""

from __future__ import annotations

import csv
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE_DIR = ROOT / "state"
HALT_FILE = STATE_DIR / "HALT"
DEFAULT_JOURNAL = STATE_DIR / "trades.csv"
HALT_ENV = "TRADING_HALTED"
TRUE_VALUES = {"1", "true", "yes", "on"}


def halt_env_active(env_var: str = HALT_ENV) -> bool:
    return os.environ.get(env_var, "").strip().lower() in TRUE_VALUES


def halt_reason(halt_path: Path | None = None) -> str | None:
    """Return why trading is halted, or None when entries are allowed."""
    target = Path(halt_path or HALT_FILE)
    if target.exists():
        return f"HALT file: {target}"
    if halt_env_active():
        return f"{HALT_ENV}=true"
    return None


def is_halted(halt_path: Path | None = None) -> bool:
    return halt_reason(halt_path) is not None


def halt_active(halt_path: Path | None = None) -> bool:
    return is_halted(halt_path)


def set_halt(reason: str, halt_path: Path | None = None) -> Path:
    target = Path(halt_path or HALT_FILE)
    target.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    target.write_text(f"{stamp} {reason}\n", encoding="utf-8")
    return target


def clear_halt(halt_path: Path | None = None) -> None:
    target = Path(halt_path or HALT_FILE)
    if target.exists():
        target.unlink()


def daily_loss_breached(equity: float, day_start_equity: float, limit_pct: float = 3.0) -> bool:
    if day_start_equity <= 0:
        return False
    loss_pct = (day_start_equity - equity) / day_start_equity * 100
    return loss_pct >= limit_pct


def drawdown_breached(equity: float, peak_equity: float, limit_pct: float = 10.0) -> bool:
    if peak_equity <= 0:
        return False
    drawdown_pct = (peak_equity - equity) / peak_equity * 100
    return drawdown_pct >= limit_pct


def consecutive_losses(journal_path: Path | None = None, count: int = 3, today: str | None = None) -> bool:
    """True when the last ``count`` closed trades are losses.

    When ``today`` is given (YYYY-MM-DD), the streak only blocks entries on the
    day of the last loss: the rule is a pause for the rest of that day.
    """
    target = Path(journal_path or DEFAULT_JOURNAL)
    if not target.is_file():
        return False
    results: list[float] = []
    last_closed_at = ""
    with target.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            try:
                qty = float(row["qty"])
                entry = float(row["entry"])
                exit_price = float(row["exit"])
                fees = float(row.get("fees") or 0.0)
            except (KeyError, TypeError, ValueError):
                continue
            side = (row.get("side") or "long").strip().lower()
            pnl = (exit_price - entry) * qty if side != "short" else (entry - exit_price) * qty
            results.append(pnl - fees)
            last_closed_at = (row.get("closed_at") or "").strip()
    if len(results) < count:
        return False
    if not all(value < 0 for value in results[-count:]):
        return False
    if today and last_closed_at[:10] != today:
        return False
    return True


def entry_gates(
    equity: float,
    day_start_equity: float,
    peak_equity: float,
    journal_path: Path | None = None,
    halt_path: Path | None = None,
    daily_limit_pct: float = 3.0,
    drawdown_limit_pct: float = 10.0,
    loss_streak: int = 3,
    today: str | None = None,
) -> list[str]:
    """Return the list of reasons blocking new entries (empty = allowed)."""
    reasons: list[str] = []
    if is_halted(halt_path):
        reasons.append("HALT activo")
    if daily_loss_breached(equity, day_start_equity, daily_limit_pct):
        reasons.append(f"pérdida diaria >= {daily_limit_pct:g}%")
    if drawdown_breached(equity, peak_equity, drawdown_limit_pct):
        reasons.append(f"drawdown >= {drawdown_limit_pct:g}%")
    if consecutive_losses(journal_path, loss_streak, today=today):
        reasons.append(f"{loss_streak} pérdidas consecutivas")
    return reasons
