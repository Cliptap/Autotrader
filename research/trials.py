"""Trial registry and search-family definition for DSR.

Every hypothesis and every configuration evaluated must be recorded before it
can be used to compute a Deflated Sharpe Ratio. The registry is the source of
truth for the number of trials and the variance of their Sharpe ratios.

Deflation is **family-scoped**: per-period Sharpe estimates are only comparable
within trials of the same search family (signal theme, asset universe/class,
bar interval and data source). Mixing 5m/1h/1d or equity/credit/crypto trials in
one variance inflates SR0 and makes the gate meaningless. See
``docs/research-dsr.md``.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from statistics import variance
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TRIALS_FILE = ROOT / "research" / "trials.jsonl"

TSMOM_STRATEGIES = {
    "tsmom",
    "tsmom_fng",
    "tsmom_funding",
    "tsmom_overlay",
    "tsmom_overlay_funding",
}


def infer_family(
    strategy: str | None = None,
    interval: str | None = None,
    market: str | None = None,
    source: str | None = None,
    hypothesis: str | None = None,
) -> str:
    """Return the canonical search-family key for a trial.

    Families group comparable searches: same signal theme, asset class and
    bar interval. Explicit family labels in a trial override this derivation.
    """
    name = str(strategy or "").strip().lower()
    bar = str(interval or "1d").strip().lower() or "1d"
    market_text = str(market or "").strip().lower()
    source_text = str(source or "").lower()
    hypothesis_text = str(hypothesis or "")
    is_stocks = market_text == "stocks" or "yahoo" in source_text or "alpha_bazaar" in source_text
    asset = "stocks" if is_stocks else "crypto"

    if name in TSMOM_STRATEGIES:
        return f"tsmom_{asset}_{bar}"
    if name == "csmom":
        return f"csmom_{asset}_{bar}"
    if name == "mop":
        return f"mop_{asset}_{bar}"
    if name == "meanrev":
        return f"meanrev_{asset}_{bar}"
    if name.startswith("funding_carry"):
        # Simplified/basis/rebalanced carry all produce daily equity returns.
        return "funding_carry_crypto_1d"
    if name == "stablecoin_flow":
        return f"stablecoin_flow_{asset}_{bar}"
    if not name and (
        hypothesis_text.startswith("P6")
        or "alpha_bazaar" in source_text
        or "coliseum" in source_text
    ):
        return "social_consensus"
    return f"other_{name or 'unknown'}_{bar}"


def family_of(trial: dict[str, Any]) -> str:
    explicit = trial.get("family")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    params = trial.get("params") if isinstance(trial.get("params"), dict) else {}
    data = trial.get("data") if isinstance(trial.get("data"), dict) else {}
    return infer_family(
        strategy=params.get("strategy"),
        interval=data.get("interval"),
        market=data.get("market"),
        source=data.get("source"),
        hypothesis=trial.get("hypothesis"),
    )


def record_trial(
    hypothesis: str,
    params: dict,
    data: dict,
    result: dict,
    verdict: str,
    notes: str = "",
    path: Path | None = None,
    family: str | None = None,
) -> dict:
    target = Path(path or TRIALS_FILE)
    target.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "id": f"t-{uuid.uuid4().hex[:8]}",
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hypothesis": hypothesis,
        "family": family
        or infer_family(
            strategy=(params or {}).get("strategy"),
            interval=(data or {}).get("interval"),
            market=(data or {}).get("market"),
            source=(data or {}).get("source"),
            hypothesis=hypothesis,
        ),
        "params": params,
        "data": data,
        "result": result,
        "verdict": verdict,
        "notes": notes,
    }
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def read_trials(path: Path | None = None) -> list[dict]:
    target = Path(path or TRIALS_FILE)
    if not target.is_file():
        return []
    trials: list[dict] = []
    with target.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict):
                trials.append(entry)
    return trials


def trial_stats(path: Path | None = None, family: str | None = None) -> dict:
    """Count trials and variance of their per-period Sharpe ratios.

    With ``family`` set, only trials in that family are included. ``n`` is the
    number of trials with a valid ``sharpe_per_period`` (the sample that can
    actually enter the DSR null distribution); ``records`` is the raw number of
    matching registry entries.
    """
    trials = read_trials(path)
    if family is not None:
        trials = [trial for trial in trials if family_of(trial) == family]
    sharpes = [
        float(trial["result"]["sharpe_per_period"])
        for trial in trials
        if isinstance(trial.get("result"), dict)
        and trial["result"].get("sharpe_per_period") is not None
    ]
    return {
        "n": len(sharpes),
        "records": len(trials),
        "sharpes": sharpes,
        "sharpe_variance": variance(sharpes) if len(sharpes) > 1 else 0.0,
    }
