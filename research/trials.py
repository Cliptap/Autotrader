"""Trial registry.

Every hypothesis and every configuration evaluated must be recorded before it
can be used to compute a Deflated Sharpe Ratio. The registry is the source of
truth for the number of trials and the variance of their Sharpe ratios.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from statistics import variance

ROOT = Path(__file__).resolve().parent.parent
TRIALS_FILE = ROOT / "research" / "trials.jsonl"


def record_trial(
    hypothesis: str,
    params: dict,
    data: dict,
    result: dict,
    verdict: str,
    notes: str = "",
    path: Path | None = None,
) -> dict:
    target = Path(path or TRIALS_FILE)
    target.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "id": f"t-{uuid.uuid4().hex[:8]}",
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hypothesis": hypothesis,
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


def trial_stats(path: Path | None = None) -> dict:
    """Count trials and variance of their per-period Sharpe ratios."""
    trials = read_trials(path)
    sharpes = [
        float(trial["result"]["sharpe_per_period"])
        for trial in trials
        if isinstance(trial.get("result"), dict)
        and trial["result"].get("sharpe_per_period") is not None
    ]
    return {
        "n": len(trials),
        "sharpes": sharpes,
        "sharpe_variance": variance(sharpes) if len(sharpes) > 1 else 0.0,
    }
