#!/usr/bin/env python3
"""Reconcile a two-leg carry paper state against spot and perp venue quantities.

Usage:
    python scripts/reconcile_carry.py \
      --spot-file state/spot_leg.json --perp-file state/perp_leg.json
    python scripts/reconcile_carry.py --spot-json '{"BTCUSDT":0.02}' --perp-json '{"BTCUSDT":0.02}'
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from carry_venue import reconcile_two_leg  # noqa: E402


def _load_mapping(inline: str | None, path: str | None) -> dict[str, float]:
    if inline:
        data = json.loads(inline)
    elif path:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    else:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("se esperaba un objeto JSON {symbol: qty}")
    return {str(key).upper(): float(value) for key, value in data.items()}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Reconcilia las dos patas (spot long / perp short) de carry.")
    parser.add_argument("--state", default=str(ROOT / "state" / "carry_paper.json"))
    parser.add_argument("--spot-json")
    parser.add_argument("--spot-file")
    parser.add_argument("--perp-json")
    parser.add_argument("--perp-file")
    parser.add_argument("--tolerance", type=float, default=1e-8)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        state = json.loads(Path(args.state).read_text(encoding="utf-8"))
        spot = _load_mapping(args.spot_json, args.spot_file)
        perp = _load_mapping(args.perp_json, args.perp_file)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    findings = reconcile_two_leg(state, spot, perp, tolerance=args.tolerance)
    if args.json:
        print(json.dumps([finding.as_dict() for finding in findings], indent=2))
    elif not findings:
        print("Reconciliación de dos patas sin diferencias: spot y perp coinciden con el estado.")
    else:
        print(f"Reconciliación de dos patas: {len(findings)} hallazgos")
        for finding in findings:
            print(f"  [{finding.severity.upper()}] {finding.subject:<18} {finding.kind:<24} {finding.detail}")
    return 2 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
