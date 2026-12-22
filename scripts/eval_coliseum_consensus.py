#!/usr/bin/env python3
"""P6.2 historical event study: AI Trading Coliseum agent consensus.

Reads the cached full trade tape (data/social/aicoliseum.jsonl) and Binance
Vision 5m klines, builds consensus bursts of >= min-agents distinct agents
opening the same side within a bucket, applies a per-symbol cooldown, and
measures signed forward returns net of round-trip costs at several 5m horizons.

Preregistered card:
    research/hypotheses/p6-coliseum-consensus-2026-12-22.md

Usage:
    python scripts/eval_coliseum_consensus.py
    python scripts/eval_coliseum_consensus.py --json
    python scripts/eval_coliseum_consensus.py --record --verdict reject --notes "..."
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from research.data import load_klines  # noqa: E402
from research.trials import record_trial  # noqa: E402

DEFAULT_TRADES = ROOT / "data" / "social" / "aicoliseum.jsonl"
DEFAULT_DATA = ROOT / "data" / "history"
DEFAULT_HORIZONS = "3,6,12,48"


@dataclass(frozen=True)
class Entry:
    timestamp: datetime
    symbol: str
    side: str  # long | short
    agent: str


def _parse_timestamp(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            moment = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def load_entries(path: Path) -> list[Entry]:
    entries: list[Entry] = []
    if not path.is_file():
        raise FileNotFoundError(f"no existe {path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not str(row.get("item_id", "")).startswith("trade:"):
            continue
        raw = row.get("raw") or {}
        reasoning = str(raw.get("reasoning") or "")
        if reasoning.startswith("CLOSE "):
            continue
        if "MR-LONG" in reasoning:
            side = "long"
        elif "MR-SHORT" in reasoning:
            side = "short"
        else:
            continue
        moment = _parse_timestamp(raw.get("timestamp") or row.get("ts"))
        symbol = str(raw.get("symbol") or "").strip().upper()
        agent = str(raw.get("agent_name") or raw.get("agent_id") or "").strip()
        if moment is None or not symbol or not agent:
            continue
        entries.append(Entry(moment, symbol, side, agent))
    return entries


def floor_bucket(moment: datetime, bucket_minutes: int) -> datetime:
    minute = (moment.minute // bucket_minutes) * bucket_minutes
    return moment.replace(minute=minute, second=0, microsecond=0)


def consensus_events(
    entries: list[Entry],
    bucket_minutes: int = 15,
    min_agents: int = 3,
    cooldown_hours: float = 4.0,
) -> list[dict[str, Any]]:
    buckets: dict[tuple[str, str, datetime], set[str]] = {}
    for entry in entries:
        bucket = floor_bucket(entry.timestamp, bucket_minutes)
        buckets.setdefault((entry.symbol, entry.side, bucket), set()).add(entry.agent)

    candidates: list[dict[str, Any]] = []
    for (symbol, side, bucket), agents in buckets.items():
        if len(agents) < min_agents:
            continue
        signal_time = bucket + timedelta(minutes=bucket_minutes)
        candidates.append(
            {
                "symbol": symbol,
                "side": side,
                "signal_time": signal_time,
                "agents": len(agents),
            }
        )
    candidates.sort(key=lambda item: (item["symbol"], item["signal_time"], item["side"]))

    selected: list[dict[str, Any]] = []
    last_by_symbol: dict[str, datetime] = {}
    for candidate in candidates:
        symbol = candidate["symbol"]
        previous = last_by_symbol.get(symbol)
        if previous is not None:
            elapsed = (candidate["signal_time"] - previous).total_seconds()
            if elapsed < cooldown_hours * 3600:
                continue
        selected.append(candidate)
        last_by_symbol[symbol] = candidate["signal_time"]
    selected.sort(key=lambda item: (item["signal_time"], item["symbol"]))
    return selected


def _summary(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    count = len(values)
    mean = sum(values) / count
    sorted_values = sorted(values)
    median = sorted_values[count // 2] if count % 2 else (sorted_values[count // 2 - 1] + sorted_values[count // 2]) / 2
    if count > 1:
        variance = sum((value - mean) ** 2 for value in values) / (count - 1)
        stderr = math.sqrt(variance / count)
    else:
        stderr = 0.0
    return {
        "n": count,
        "mean": mean,
        "median": median,
        "hit_rate": sum(1 for value in values if value > 0) / count,
        "t_stat": mean / stderr if stderr > 0 else None,
    }


def evaluate(
    events: list[dict[str, Any]],
    data_dir: Path,
    horizons: list[int],
    fee: float,
    slippage: float,
) -> dict[str, Any]:
    roundtrip = 2.0 * (fee + slippage)
    by_symbol: dict[str, list[Any]] = {}
    bars_cache: dict[str, list[Any]] = {}
    ts_cache: dict[str, list[int]] = {}
    missing_data: set[str] = set()
    results_by_horizon: dict[str, dict[str, Any]] = {
        str(horizon): {"signed_gross": [], "signed_net": [], "long_net": [], "short_net": [], "long_gross": [], "short_gross": []}
        for horizon in horizons
    }

    for event in events:
        symbol = event["symbol"]
        if symbol not in bars_cache:
            path = data_dir / "klines" / "spot" / f"{symbol}USDT" / "5m.csv"
            if not path.is_file():
                missing_data.add(symbol)
                bars_cache[symbol] = []
                ts_cache[symbol] = []
            else:
                bars = load_klines(path)
                bars_cache[symbol] = bars
                ts_cache[symbol] = [bar.timestamp for bar in bars]
        bars = bars_cache[symbol]
        if not bars:
            continue
        timestamps = ts_cache[symbol]
        signal_ms = int(event["signal_time"].timestamp() * 1000)
        if signal_ms < timestamps[0]:
            continue
        entry_index = bisect_right(timestamps, signal_ms)
        if entry_index >= len(bars):
            continue
        if timestamps[entry_index] - signal_ms > 15 * 60 * 1000:
            continue
        sign = 1.0 if event["side"] == "long" else -1.0
        for horizon in horizons:
            exit_index = entry_index + horizon
            if exit_index >= len(bars):
                continue
            raw = bars[exit_index].open / bars[entry_index].open - 1.0
            gross = sign * raw
            net = gross - roundtrip
            bucket = results_by_horizon[str(horizon)]
            bucket["signed_gross"].append(gross)
            bucket["signed_net"].append(net)
            if event["side"] == "long":
                bucket["long_net"].append(net)
                bucket["long_gross"].append(gross)
            else:
                bucket["short_net"].append(net)
                bucket["short_gross"].append(gross)

    horizons_out: dict[str, Any] = {}
    for horizon in horizons:
        bucket = results_by_horizon[str(horizon)]
        horizons_out[str(horizon)] = {
            "bars": horizon,
            "minutes": horizon * 5,
            "all": _summary(bucket["signed_net"]),
            "gross_all": _summary(bucket["signed_gross"]),
            "long": _summary(bucket["long_net"]),
            "short": _summary(bucket["short_net"]),
            "long_gross": _summary(bucket["long_gross"]),
            "short_gross": _summary(bucket["short_gross"]),
        }
    return {
        "roundtrip_cost": roundtrip,
        "events": len(events),
        "missing_symbols": sorted(missing_data),
        "horizons": horizons_out,
    }


def suggested_verdict(evaluation: dict[str, Any], primary_horizon: int = 3) -> str:
    primary = evaluation["horizons"].get(str(primary_horizon), {})
    all_summary = primary.get("all") or {}
    long_summary = primary.get("long") or {}
    if all_summary.get("n", 0) < 60:
        return "insufficient_sample"
    t_stat = all_summary.get("t_stat")
    if (
        all_summary.get("mean", 0) > 0
        and t_stat is not None
        and t_stat >= 1.65
        and all_summary.get("hit_rate", 0) > 0.5
        and long_summary.get("mean", 0) > 0
    ):
        return "candidate_research"
    return "reject"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="P6.2 consensus histórico de AI Trading Coliseum.")
    parser.add_argument("--trades", default=str(DEFAULT_TRADES))
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--bucket-min", type=int, default=15)
    parser.add_argument("--min-agents", type=int, default=3)
    parser.add_argument("--cooldown-hours", type=float, default=4.0)
    parser.add_argument("--horizons", default=DEFAULT_HORIZONS, help="barras 5m separadas por coma")
    parser.add_argument("--fee", type=float, default=0.001)
    parser.add_argument("--slippage", type=float, default=0.0005)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--verdict", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    horizons = sorted({int(item) for item in args.horizons.split(",") if item.strip()})
    entries = load_entries(Path(args.trades))
    events = consensus_events(entries, args.bucket_min, args.min_agents, args.cooldown_hours)
    evaluation = evaluate(events, Path(args.data), horizons, args.fee, args.slippage)
    primary_horizon = horizons[0] if horizons else 3
    verdict = args.verdict or suggested_verdict(evaluation, primary_horizon)
    payload = {
        "params": {
            "bucket_min": args.bucket_min,
            "min_agents": args.min_agents,
            "cooldown_hours": args.cooldown_hours,
            "horizons": horizons,
            "fee": args.fee,
            "slippage": args.slippage,
        },
        "entries_loaded": len(entries),
        "evaluation": evaluation,
        "suggested_verdict": suggested_verdict(evaluation, primary_horizon),
        "verdict": verdict,
    }

    if args.record:
        primary = evaluation["horizons"].get(str(primary_horizon), {})
        all_summary = primary.get("all") or {}
        long_summary = primary.get("long") or {}
        entry = record_trial(
            hypothesis=(
                "P6.2-H: >=3 distinct AI Trading Coliseum agents open same side within 15m bucket "
                "predicts 15m signed return net of 0.30% roundtrip costs"
            ),
            params={
                "bucket_min": args.bucket_min,
                "min_agents": args.min_agents,
                "cooldown_hours": args.cooldown_hours,
                "horizons": horizons,
                "fee": args.fee,
                "slippage": args.slippage,
            },
            data={
                "source": "aicoliseum+binance_vision_5m",
                "symbols": sorted({entry_item["symbol"] for entry_item in events}),
                "events": len(events),
                "entries_loaded": len(entries),
            },
            result={
                "n_events": all_summary.get("n", 0),
                "mean_net": all_summary.get("mean"),
                "median_net": all_summary.get("median"),
                "hit_rate": all_summary.get("hit_rate"),
                "t_stat": all_summary.get("t_stat"),
                "long_n": long_summary.get("n", 0),
                "long_mean_net": long_summary.get("mean"),
                "long_hit_rate": long_summary.get("hit_rate"),
                "primary_horizon_bars": primary_horizon,
                "roundtrip_cost": evaluation["roundtrip_cost"],
                "horizons": evaluation["horizons"],
            },
            verdict=verdict,
            notes=args.notes,
        )
        payload["trial_id"] = entry["id"]

    if args.json:
        print(json.dumps(payload, indent=2, default=str))
        return 0

    print("P6.2 histórico — consenso AI Trading Coliseum")
    print(f"  entradas={len(entries)}  eventos_consenso={len(events)}  cooldown={args.cooldown_hours}h")
    print(f"  costo ida y vuelta {evaluation['roundtrip_cost'] * 100:.2f}%")
    if evaluation["missing_symbols"]:
        print(f"  sin klines 5m: {', '.join(evaluation['missing_symbols'])}")
    for horizon in horizons:
        item = evaluation["horizons"][str(horizon)]
        all_summary = item["all"]
        long_summary = item["long"]
        short_summary = item["short"]
        if not all_summary.get("n"):
            print(f"  horizonte {horizon} barras ({horizon * 5}m): sin eventos con datos")
            continue
        print(
            f"  horizonte {horizon} barras ({horizon * 5}m): n={all_summary['n']} "
            f"neto={all_summary['mean'] * 100:+.3f}% hit={all_summary['hit_rate'] * 100:.1f}% "
            f"t={all_summary['t_stat'] if all_summary['t_stat'] is None else round(all_summary['t_stat'], 2)} "
            f"| long n={long_summary.get('n', 0)} neto={long_summary.get('mean', 0) * 100:+.3f}% "
            f"| short n={short_summary.get('n', 0)} neto={short_summary.get('mean', 0) * 100:+.3f}%"
        )
    print(f"  sugerido: {payload['suggested_verdict']} · veredicto: {verdict}")
    if args.record:
        print(f"  trial registrado: {payload['trial_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
