#!/usr/bin/env python3
"""Paper forward runner for the delta-neutral funding carry (P8.5).

Mirrors the P8.4 rebalanced research model (daily notional rebalance to
``target_notional_pct`` of current equity per symbol, ``rebalance_band``
relative) on top of :class:`carry_venue.CarryPaperVenue`. It fetches public
Binance spot/perp/funding data (no keys) and never places real orders.

The carry is always-on and delta-neutral, so its hard risk exit is the margin
liquidation (equity < maintenance margin), not a directional stop. Funding is
accrued per 8h settlement; the notional is rebalanced once per UTC day.

Usage:
    python carry_trader.py --once
    python carry_trader.py --once --dry-run
    python carry_trader.py run --interval-seconds 3600
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from carry_venue import CarryPaperVenue, reconcile_two_leg  # noqa: E402

STATE_DIR = ROOT / "state"
STATE_FILE = STATE_DIR / "carry_paper.json"
LOG_FILE = STATE_DIR / "carry_trader_log.jsonl"

SPOT_TICKER_API = "https://api.binance.com/api/v3/ticker/price"
PERP_PREMIUM_API = "https://fapi.binance.com/fapi/v1/premiumIndex"
FUNDING_API = "https://fapi.binance.com/fapi/v1/fundingRate"
_HEADERS = {"User-Agent": "autotrader-carry/1.0"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime | None = None) -> str:
    return (moment or utcnow()).isoformat(timespec="seconds")


@dataclass
class CarryTraderConfig:
    symbols: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT")
    target_notional_pct: float = 0.20
    gross_notional_pct: float | None = None
    rebalance_band: float = 0.05
    spot_fee: float = 0.0010
    spot_slippage: float = 0.0002
    perp_fee: float = 0.0005
    perp_slippage: float = 0.0002
    initial_margin_rate: float = 0.20
    maintenance_margin_rate: float = 0.10
    liquidation_fee: float = 0.005
    initial_equity: float = 10_000.0
    state_path: Path = STATE_FILE
    log_path: Path = LOG_FILE
    dry_run: bool = False

    def per_symbol_notional_pct(self) -> float:
        """Target notional % of equity per symbol; gross option splits evenly."""
        if self.gross_notional_pct is not None:
            return self.gross_notional_pct / len(self.symbols) if self.symbols else 0.0
        return self.target_notional_pct


def _http_json(url: str, timeout: float = 10.0):
    request = urllib.request.Request(url, headers=_HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return json.loads(response.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def fetch_spot_prices(symbols: tuple[str, ...]) -> dict[str, float]:
    prices: dict[str, float] = {}
    for symbol in symbols:
        data = _http_json(f"{SPOT_TICKER_API}?symbol={symbol}")
        if isinstance(data, dict) and data.get("price") is not None:
            try:
                prices[symbol] = float(data["price"])
            except (TypeError, ValueError):
                continue
    return prices


def fetch_perp_prices(symbols: tuple[str, ...]) -> dict[str, float]:
    """Perpetual mark prices via premiumIndex (the mark used for funding/liquidation)."""
    marks: dict[str, float] = {}
    for symbol in symbols:
        data = _http_json(f"{PERP_PREMIUM_API}?symbol={symbol}")
        if isinstance(data, dict) and data.get("markPrice") is not None:
            try:
                marks[symbol] = float(data["markPrice"])
            except (TypeError, ValueError):
                continue
    return marks


def fetch_funding_events(symbol: str, start_ms: int, end_ms: int) -> dict[int, float]:
    url = f"{FUNDING_API}?symbol={symbol}&startTime={start_ms}&endTime={end_ms}&limit=100"
    data = _http_json(url)
    if not isinstance(data, list):
        return {}
    rates: dict[int, float] = {}
    for row in data:
        try:
            rates[int(row["fundingTime"])] = float(row["fundingRate"])
        except (KeyError, TypeError, ValueError):
            continue
    return rates


def _log(path: Path, action: str, now: datetime | None = None, **fields) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": iso(now), "action": action, **fields}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _self_check(venue: CarryPaperVenue, symbols: tuple[str, ...]) -> list[dict]:
    """Verify the two legs stay balanced (spot qty == perp qty) and reconcile."""
    state = venue.state
    spot_balances = {s: float((state.get("spot") or {}).get(s, {}).get("qty", 0.0)) for s in symbols}
    perp_qty = {s: float((state.get("perp") or {}).get(s, {}).get("qty", 0.0)) for s in symbols}
    return [finding.as_dict() for finding in reconcile_two_leg(state, spot_balances, perp_qty)]


def run_cycle(
    venue: CarryPaperVenue,
    config: CarryTraderConfig,
    now: datetime | None = None,
) -> dict:
    now = now or utcnow()
    now_ms = int(now.timestamp() * 1000)
    symbols = config.symbols
    actions: list[dict] = []

    spot_prices = fetch_spot_prices(symbols)
    perp_prices = fetch_perp_prices(symbols)
    if not spot_prices or not perp_prices or set(symbols) - set(spot_prices) - set(perp_prices):
        missing = [s for s in symbols if s not in spot_prices or s not in perp_prices]
        return {"blocked": f"sin precios: {missing}", "actions": [], "equity": None}

    # 1. Open pairs on first run (always-on carry, delta-neutral entry).
    opened = []
    per_symbol_pct = config.per_symbol_notional_pct()
    if not config.dry_run:
        equity = venue.equity(spot_prices, perp_prices)
        for symbol in symbols:
            if symbol in (venue.state.get("spot") or {}):
                continue
            target = equity * per_symbol_pct
            trade = venue.open_pair(symbol, target, spot_prices[symbol], perp_prices[symbol], now=now)
            if trade:
                opened.append(trade)
                _log(config.log_path, "open", now=now, **{k: trade[k] for k in ("symbol", "qty", "spot_price", "perp_price")})
        actions.extend({"type": "open", **trade} for trade in opened)

    # 2. Accrue funding for 8h settlements since the last processed event.
    last_funding_time = int(venue.state.get("last_funding_time") or 0)
    if last_funding_time == 0:
        # First run: accrue only from now onward, never historical settlements.
        last_funding_time = now_ms
        venue.state["last_funding_time"] = last_funding_time
    max_new_ts = last_funding_time
    funding_accrued = 0.0
    if not config.dry_run:
        for symbol in symbols:
            if symbol not in (venue.state.get("perp") or {}):
                continue
            events = fetch_funding_events(symbol, last_funding_time, now_ms)
            for ts, rate in sorted(events.items()):
                if ts <= last_funding_time or ts > now_ms:
                    continue
                amount = venue.accrue_funding(symbol, rate, perp_prices[symbol])
                funding_accrued += amount
                max_new_ts = max(max_new_ts, ts)
                _log(config.log_path, "funding", now=now, symbol=symbol, rate=rate, amount=round(amount, 6))
        if max_new_ts > last_funding_time:
            venue.state["last_funding_time"] = max_new_ts

    # 3. Daily notional rebalance to target % of current equity.
    rebalanced = []
    today = now.date().isoformat()
    if not config.dry_run and venue.state.get("last_rebalance_day") != today:
        equity = venue.equity(spot_prices, perp_prices)
        for symbol in symbols:
            if symbol not in (venue.state.get("spot") or {}):
                continue
            target = equity * per_symbol_pct
            trade = venue.rebalance_pair(
                symbol, target, spot_prices[symbol], perp_prices[symbol], config.rebalance_band, now=now
            )
            if trade:
                rebalanced.append(trade)
                _log(config.log_path, "rebalance", now=now, **{k: trade[k] for k in ("symbol", "side", "qty", "fees")})
        venue.state["last_rebalance_day"] = today
    actions.extend({"type": "rebalance", **trade} for trade in rebalanced)

    # 4. Margin / liquidation (hard risk exit).
    liquidated = []
    status = venue.margin_status(spot_prices, perp_prices)
    if not config.dry_run and status["breach"]:
        liquidated = venue.liquidate_all(spot_prices, perp_prices, reason="margin")
        for close in liquidated:
            _log(config.log_path, "liquidate", now=now, **{k: close[k] for k in ("symbol", "net_cash", "reason")})
    actions.extend({"type": "liquidate", **close} for close in liquidated)

    # 5. Self-check two-leg balance and persist.
    findings = _self_check(venue, symbols)
    if findings:
        _log(config.log_path, "reconcile", now=now, findings=findings)

    if not config.dry_run:
        venue.save()

    equity = venue.equity(spot_prices, perp_prices) if spot_prices else None
    return {
        "actions": actions,
        "equity": equity,
        "funding_accrued": funding_accrued,
        "margin_ratio": status.get("margin_ratio"),
        "margin_call": status.get("margin_call"),
        "blocked": [],
        "findings": findings,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Paper forward del carry de funding (P8.5).")
    parser.add_argument("command", nargs="?", default="once", choices=("once", "run"))
    parser.add_argument("--once", action="store_true", help="alias de 'once'")
    parser.add_argument("--interval-seconds", type=int, default=3600)
    parser.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT")
    parser.add_argument("--equity", type=float, default=10_000.0)
    parser.add_argument("--notional-pct", type=float, default=0.20)
    parser.add_argument(
        "--gross-notional-pct",
        type=float,
        default=None,
        help="notional total como fracción del equity, repartido en partes iguales entre los símbolos",
    )
    parser.add_argument("--rebalance-band", type=float, default=0.05)
    parser.add_argument("--state", default=str(STATE_FILE))
    parser.add_argument("--log", default=str(LOG_FILE))
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    symbols = tuple(item.strip().upper() for item in args.symbols.split(",") if item.strip())
    config = CarryTraderConfig(
        symbols=symbols,
        target_notional_pct=args.notional_pct,
        gross_notional_pct=args.gross_notional_pct,
        rebalance_band=args.rebalance_band,
        initial_equity=args.equity,
        state_path=Path(args.state),
        log_path=Path(args.log),
        dry_run=args.dry_run,
    )
    venue = CarryPaperVenue(
        config.state_path,
        initial_equity=config.initial_equity,
        spot_fee=config.spot_fee,
        perp_fee=config.perp_fee,
        spot_slippage=config.spot_slippage,
        perp_slippage=config.perp_slippage,
        initial_margin_rate=config.initial_margin_rate,
        maintenance_margin_rate=config.maintenance_margin_rate,
        liquidation_fee=config.liquidation_fee,
    )

    while True:
        outcome = run_cycle(venue, config)
        print(
            f"[{iso()}] equity={outcome['equity']} "
            f"acciones={len(outcome['actions'])} margen={outcome['margin_ratio']} "
            f"funding={outcome['funding_accrued']:+.4f} bloqueos={outcome['blocked']}"
        )
        for action in outcome["actions"]:
            print(f"  {action['type']} {action.get('symbol', '')} {action.get('side', '')} qty={action.get('qty', 0):.8g}")
        for finding in outcome["findings"]:
            print(f"  ! {finding['severity']} {finding['kind']} {finding['subject']}")
        if args.command != "run":
            break
        time.sleep(args.interval_seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
