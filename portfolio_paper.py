#!/usr/bin/env python3
"""Paper tracker for the P10.22 equal-weight sleeves portfolio.

Tracks virtual units in three existing paper books:
* tsmom_combined -> state/paper_combined.json
* carry_11       -> state/carry_paper_11.json
* macro_p10_15   -> state/paper_macro.json

At first run it allocates one third of the portfolio to each sleeve NAV
(sleeve equity / 10,000). At the first cycle of each new UTC month it
rebalances back to equal thirds. No real orders are placed and the underlying
sleeve books are not modified.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from carry_trader import fetch_perp_prices, fetch_spot_prices

STATE_DIR = ROOT / "state"
PORTFOLIO_FILE = STATE_DIR / "portfolio_paper.json"
LOG_FILE = STATE_DIR / "portfolio_paper_log.jsonl"
HISTORY_FILE = STATE_DIR / "portfolio_paper_history.csv"
INITIAL_EQUITY = 10_000.0
BASE_SLEEVE_EQUITY = 10_000.0
SLEEVES = ("tsmom_combined", "carry_11", "macro_p10_15")
CARRY_SYMBOLS = (
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "ADAUSDT", "BCHUSDT",
    "DOGEUSDT", "DOTUSDT", "LINKUSDT", "LTCUSDT", "XRPUSDT",
)
TRADER_SYMBOLS = {
    "BTC/USDT": "BTCUSDT",
    "ETH/USDT": "ETHUSDT",
    "SOL/USDT": "SOLUSDT",
    "BNB/USDT": "BNBUSDT",
}
HISTORY_HEADER = [
    "ts", "date", "equity", "tsmom_combined", "carry_11", "macro_p10_15", "rebalanced",
]


def _iso(now: datetime | None = None) -> str:
    return (now or datetime.now(UTC)).isoformat(timespec="seconds")


def _load_json(path: Path, default: dict) -> dict:
    if not path.is_file():
        return default
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else default
    except (OSError, ValueError):
        return default


def _atomic_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _append_log(path: Path, entry: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _trader_equity(state: dict, prices_slash: dict[str, float]) -> float:
    equity = float(state.get("cash", 0.0) or 0.0)
    for symbol, position in (state.get("positions") or {}).items():
        qty = float(position.get("qty", 0.0) or 0.0)
        price = float(prices_slash.get(symbol, position.get("entry_price", 0.0)) or 0.0)
        equity += qty * price
    return equity


def _carry_equity(state: dict, spot_prices: dict[str, float], perp_prices: dict[str, float]) -> float:
    equity = float(state.get("cash", 0.0) or 0.0)
    for symbol, position in (state.get("spot") or {}).items():
        qty = float(position.get("qty", 0.0) or 0.0)
        price = float(spot_prices.get(symbol, position.get("entry_price", 0.0)) or 0.0)
        equity += qty * price
    for symbol, position in (state.get("perp") or {}).items():
        qty = float(position.get("qty", 0.0) or 0.0)
        entry = float(position.get("entry_price", 0.0) or 0.0)
        mark = float(perp_prices.get(symbol, entry) or 0.0)
        equity += qty * (entry - mark)
    return equity


def sleeve_equities(
    state_dir: Path,
    spot_prices: dict[str, float],
    perp_prices: dict[str, float],
) -> dict[str, float]:
    prices_slash = {
        slash: float(spot_prices[usdt])
        for slash, usdt in TRADER_SYMBOLS.items()
        if usdt in spot_prices
    }
    return {
        "tsmom_combined": _trader_equity(
            _load_json(state_dir / "paper_combined.json", {"cash": BASE_SLEEVE_EQUITY, "positions": {}}),
            prices_slash,
        ),
        "carry_11": _carry_equity(
            _load_json(state_dir / "carry_paper_11.json", {"cash": BASE_SLEEVE_EQUITY, "spot": {}, "perp": {}}),
            spot_prices,
            perp_prices,
        ),
        "macro_p10_15": _trader_equity(
            _load_json(state_dir / "paper_macro.json", {"cash": BASE_SLEEVE_EQUITY, "positions": {}}),
            prices_slash,
        ),
    }


def update_portfolio(
    state_dir: Path,
    spot_prices: dict[str, float],
    perp_prices: dict[str, float],
    now: datetime | None = None,
    initial_equity: float = INITIAL_EQUITY,
    portfolio_file: Path | None = None,
    log_file: Path | None = None,
    history_file: Path | None = None,
) -> dict:
    moment = now or datetime.now(UTC)
    state_path = Path(portfolio_file or state_dir / "portfolio_paper.json")
    log_path = Path(log_file or state_dir / "portfolio_paper_log.jsonl")
    hist_path = Path(history_file or state_dir / "portfolio_paper_history.csv")
    equities = sleeve_equities(state_dir, spot_prices, perp_prices)
    nav = {name: max(equities[name] / BASE_SLEEVE_EQUITY, 1e-12) for name in SLEEVES}
    month = moment.strftime("%Y-%m")
    state = _load_json(state_path, {"units": None, "last_rebalance_month": None})
    rebalanced = False
    if not isinstance(state.get("units"), dict) or not all(name in state["units"] for name in SLEEVES):
        units = {name: (initial_equity / len(SLEEVES)) / nav[name] for name in SLEEVES}
        rebalanced = True
    else:
        units = {name: float(state["units"][name]) for name in SLEEVES}
        if state.get("last_rebalance_month") != month:
            equity_before = sum(units[name] * nav[name] for name in SLEEVES)
            units = {name: (equity_before / len(SLEEVES)) / nav[name] for name in SLEEVES}
            rebalanced = True
    values = {name: units[name] * nav[name] for name in SLEEVES}
    equity = sum(values.values())
    peak = max(float(state.get("peak_equity", equity)), equity)
    state = {
        "initial_equity": initial_equity,
        "equity": equity,
        "peak_equity": peak,
        "last_rebalance_month": month,
        "units": units,
        "nav": nav,
        "sleeve_equities": equities,
        "sleeve_values": values,
        "updated_at": _iso(moment),
    }
    _atomic_write(state_path, state)
    entry = {
        "ts": _iso(moment),
        "action": "rebalance" if rebalanced else "cycle",
        "equity": equity,
        "sleeve_values": values,
        "sleeve_equities": equities,
        "rebalanced": rebalanced,
    }
    _append_log(log_path, entry)
    exists = hist_path.is_file()
    hist_path.parent.mkdir(parents=True, exist_ok=True)
    with hist_path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HISTORY_HEADER)
        if not exists:
            writer.writeheader()
        writer.writerow(
            {
                "ts": _iso(moment),
                "date": moment.date().isoformat(),
                "equity": f"{equity:.6f}",
                "tsmom_combined": f"{values['tsmom_combined']:.6f}",
                "carry_11": f"{values['carry_11']:.6f}",
                "macro_p10_15": f"{values['macro_p10_15']:.6f}",
                "rebalanced": int(rebalanced),
            }
        )
    return state | {"rebalanced": rebalanced}


def run_once(
    now: datetime | None = None,
    state_dir: Path | None = None,
) -> dict:
    directory = Path(state_dir or STATE_DIR)
    spot = fetch_spot_prices(CARRY_SYMBOLS)
    perp = fetch_perp_prices(CARRY_SYMBOLS)
    missing = [symbol for symbol in CARRY_SYMBOLS if symbol not in spot or symbol not in perp]
    if missing:
        raise RuntimeError(f"precios faltantes para cartera: {missing}")
    return update_portfolio(directory, spot, perp, now=now)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Tracker paper de cartera equal-weight P10.22.")
    parser.add_argument("command", nargs="?", default="once", choices=("once", "run"))
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval-seconds", type=int, default=3600)
    args = parser.parse_args(argv)
    while True:
        result = run_once()
        print(
            f"[{_iso()}] portfolio equity=${result['equity']:.2f} "
            f"tsmom=${result['sleeve_values']['tsmom_combined']:.2f} "
            f"carry=${result['sleeve_values']['carry_11']:.2f} "
            f"macro=${result['sleeve_values']['macro_p10_15']:.2f} "
            f"rebalanced={result['rebalanced']}"
        )
        if args.command != "run":
            break
        time.sleep(args.interval_seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
