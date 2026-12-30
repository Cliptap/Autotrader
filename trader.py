#!/usr/bin/env python3
"""Autonomous strategy runner.

Runs a strategy on bar close, rebalances a venue and protects positions:

* paper (default): PaperVenue with simulated fills, fees and slippage
* ccxt: real or testnet orders (requires AUTOTRADE_ENABLED + ALLOW_LIVE)

The runner is deterministic and does not call an LLM. It checks the circuit
breakers in risk_controls before opening positions, enforces stops/targets on
paper positions and registers risk plans for live positions.

Usage:
    python trader.py --once
    python trader.py --once --dry-run
    python trader.py --once --venue ccxt --symbols BTC/USDT,ETH/USDT
    python trader.py run --interval-seconds 3600
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from env import env, load_env  # noqa: E402
from research.data import load_funding  # noqa: E402
from research.engine import Bar, HistoryView, align_bars  # noqa: E402
from research.strategies.tsmom import Tsmom, TsmomParams  # noqa: E402
from research.strategies.tsmom_combined import TsmomOverlayFunding  # noqa: E402
from research.strategies.tsmom_filters import (  # noqa: E402
    TsmomFngParams,
    TsmomFundingFilter,
    TsmomFundingParams,
)
from research.macro_regime import (  # noqa: E402
    MacroRegimeParams,
    MacroRegimePortfolioStrategy,
    load_trend_by_day,
)
from research.strategies.tsmom_overlay import TsmomOverlayParams, TsmomPortfolioOverlay  # noqa: E402
from research.stocks import sync_stock_history  # noqa: E402
from risk_controls import entry_gates  # noqa: E402

STATE_DIR = ROOT / "state"
PAPER_FILE = STATE_DIR / "paper.json"
JOURNAL_FILE = STATE_DIR / "trades.csv"
HALT_FILE = STATE_DIR / "HALT"
LOG_FILE = STATE_DIR / "trader_log.jsonl"
PAPER_STRATEGIES = ("tsmom", "overlay", "funding", "combined", "macro")
DATA_DIR = ROOT / "data" / "history"
MACRO_SYMBOLS = ("SPY", "UUP")
FUNDING_DIR = ROOT / "data" / "history" / "funding"
FUNDING_API = "https://fapi.binance.com/fapi/v1/fundingRate"

JOURNAL_HEADER = [
    "id", "opened_at", "closed_at", "symbol", "market", "side", "qty",
    "entry", "exit", "fees", "stop", "target", "risk_pct", "thesis", "notes",
]
TIMEFRAME_MS = {"1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime | None = None) -> str:
    return (moment or utcnow()).isoformat(timespec="seconds")


# ─── CONFIG ───────────────────────────────────────────
@dataclass
class TraderConfig:
    strategy: str = "tsmom"
    symbols: list[str] = field(default_factory=lambda: ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT"])
    interval: str = "1d"
    lookbacks: tuple[int, ...] = (20, 40, 80)
    vol_window: int = 30
    vol_target: float = 0.10
    max_weight: float = 0.5
    max_total_weight: float = 1.0
    funding_threshold: float = 0.0003
    funding_multiplier: float = 0.5
    fee_rate: float = 0.001
    slippage: float = 0.0005
    stop_pct: float = 8.0
    target_r: float = 2.0
    rebalance_threshold: float = 0.01
    initial_equity: float = 10_000.0
    drawdown_limit_pct: float = 15.0
    venue: str = "paper"
    dry_run: bool = False
    use_stops: bool = True


@dataclass
class Paths:
    state_dir: Path = STATE_DIR
    journal: Path = JOURNAL_FILE
    halt: Path = HALT_FILE
    log: Path = LOG_FILE
    paper_filename: str = "paper.json"

    def paper_file(self) -> Path:
        return self.state_dir / self.paper_filename


def paths_for(strategy: str = "tsmom", state_dir: Path | None = None) -> Paths:
    """State/journal/log paths per paper strategy; baseline keeps canonical files."""
    directory = Path(state_dir or STATE_DIR)
    name = strategy if strategy in PAPER_STRATEGIES else "tsmom"
    if name == "tsmom":
        return Paths(
            state_dir=directory,
            journal=directory / "trades.csv",
            halt=directory / "HALT",
            log=directory / "trader_log.jsonl",
            paper_filename="paper.json",
        )
    return Paths(
        state_dir=directory,
        journal=directory / f"trades_{name}.csv",
        halt=directory / "HALT",
        log=directory / f"trader_log_{name}.jsonl",
        paper_filename=f"paper_{name}.json",
    )


# ─── PAPER VENUE ──────────────────────────────────────
class PaperVenue:
    def __init__(self, path: Path, initial_equity: float = 10_000.0, fee_rate: float = 0.001, slippage: float = 0.0005):
        self.path = Path(path)
        self.fee_rate = fee_rate
        self.slippage = slippage
        self.state = self._load(initial_equity)

    def _load(self, initial_equity: float) -> dict:
        if self.path.is_file():
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except ValueError:
                pass
        today = utcnow().date().isoformat()
        return {
            "cash": initial_equity,
            "positions": {},
            "equity_peak": initial_equity,
            "day_start_equity": initial_equity,
            "day": today,
            "updated_at": iso(),
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.state["updated_at"] = iso()
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def positions(self) -> dict:
        return self.state["positions"]

    def cash(self) -> float:
        return float(self.state["cash"])

    def equity(self, prices: dict[str, float]) -> float:
        total = self.cash()
        for symbol, position in self.positions().items():
            price = prices.get(symbol, position["entry_price"])
            total += float(position["qty"]) * price
        return total

    def roll_day(self, equity: float, today: str | None = None) -> None:
        today = today or utcnow().date().isoformat()
        if self.state.get("day") != today:
            self.state["day"] = today
            self.state["day_start_equity"] = equity

    def update_peak(self, equity: float) -> None:
        self.state["equity_peak"] = max(float(self.state.get("equity_peak", equity)), equity)

    def buy(self, symbol: str, notional: float, price: float, stop: float | None = None, target: float | None = None, now: datetime | None = None) -> dict | None:
        if notional <= 0 or price <= 0:
            return None
        price_exec = price * (1 + self.slippage)
        fee_rate = self.fee_rate
        budget = min(notional, self.cash() / (1 + fee_rate))
        if budget <= 0:
            return None
        qty = budget / price_exec
        fee = budget * fee_rate
        self.state["cash"] = self.cash() - budget - fee
        position = self.positions().get(symbol)
        if position:
            total_qty = float(position["qty"]) + qty
            entry = (float(position["entry_price"]) * float(position["qty"]) + price_exec * qty) / total_qty
            position.update(
                qty=total_qty,
                entry_price=entry,
                entry_fee=float(position.get("entry_fee", 0.0)) + fee,
                stop=stop if stop is not None else position.get("stop"),
                target=target if target is not None else position.get("target"),
            )
        else:
            self.positions()[symbol] = {
                "qty": qty,
                "entry_price": price_exec,
                "entry_fee": fee,
                "opened_at": iso(now),
                "stop": stop,
                "target": target,
            }
        return {"symbol": symbol, "side": "buy", "qty": qty, "price": price_exec, "fee": fee}

    def sell(self, symbol: str, qty: float, price: float, reason: str = "") -> dict | None:
        position = self.positions().get(symbol)
        if not position or qty <= 0 or price <= 0:
            return None
        qty = min(qty, float(position["qty"]))
        price_exec = price * (1 - self.slippage)
        proceeds = qty * price_exec
        fee = proceeds * self.fee_rate
        self.state["cash"] = self.cash() + proceeds - fee
        entry_fee_share = float(position.get("entry_fee", 0.0)) * (qty / float(position["qty"])) if position["qty"] else 0.0
        pnl = (price_exec - float(position["entry_price"])) * qty - fee - entry_fee_share
        closed = qty >= float(position["qty"]) - 1e-12
        trade = {
            "symbol": symbol,
            "side": "sell",
            "qty": qty,
            "price": price_exec,
            "fee": fee,
            "pnl": pnl,
            "reason": reason,
            "closed": closed,
        }
        if closed:
            self.positions().pop(symbol, None)
        else:
            position["qty"] = float(position["qty"]) - qty
            position["entry_fee"] = float(position.get("entry_fee", 0.0)) - entry_fee_share
        return trade


# ─── LIVE VENUE (CCXT) ────────────────────────────────
class CcxtVenue:
    """Thin ccxt adapter. Live trading requires AUTOTRADE_ENABLED and ALLOW_LIVE."""

    def __init__(self, fee_rate: float = 0.001, slippage: float = 0.0005):
        self.fee_rate = fee_rate
        self.slippage = slippage
        if env("AUTOTRADE_ENABLED", "false").lower() != "true":
            raise SystemExit("AUTOTRADE_ENABLED no está en true: el executor live está bloqueado")
        if env("ALLOW_LIVE", "false").lower() != "true":
            raise SystemExit("ALLOW_LIVE no está en true: usar venue paper o sandbox")
        import ccxt  # local import: tests and paper mode do not need ccxt

        factory = getattr(ccxt, env("CCXT_EXCHANGE", "binance"))
        self.exchange = factory(
            {
                "apiKey": env("CCXT_API_KEY"),
                "secret": env("CCXT_SECRET"),
                "password": env("CCXT_PASSWORD") or None,
                "enableRateLimit": True,
                "adjustForTimeDifference": True,
            }
        )
        self.exchange.load_markets()

    def positions(self) -> dict:
        return {}

    def equity(self, prices: dict[str, float]) -> float:
        balance = self.exchange.fetch_balance()
        total = float((balance.get("total") or {}).get("USDT", 0.0))
        for symbol, price in prices.items():
            base = symbol.split("/")[0]
            total += float((balance.get("total") or {}).get(base, 0.0)) * price
        return total

    def buy(self, symbol: str, notional: float, price: float, stop: float | None = None, target: float | None = None, now=None) -> dict | None:
        amount = notional / price
        order = self.exchange.create_order(symbol, "market", "buy", amount)
        return {"symbol": symbol, "side": "buy", "qty": amount, "price": price, "fee": 0.0, "order_id": order.get("id")}

    def sell(self, symbol: str, qty: float, price: float, reason: str = "") -> dict | None:
        order = self.exchange.create_order(symbol, "market", "sell", qty)
        return {"symbol": symbol, "side": "sell", "qty": qty, "price": price, "fee": 0.0, "closed": True, "reason": reason, "order_id": order.get("id")}


# ─── DATA FEED ────────────────────────────────────────
def ccxt_feed(symbols: list[str], timeframe: str = "1d", limit: int = 500) -> dict[str, list[Bar]]:
    """Public OHLCV from the exchange (no keys, mainnet data even in sandbox mode)."""
    import ccxt

    factory = getattr(ccxt, env("CCXT_EXCHANGE", "binance"))
    exchange = factory({"enableRateLimit": True})
    exchange.load_markets()
    interval_ms = TIMEFRAME_MS.get(timeframe, 86_400_000)
    now_ms = int(time.time() * 1000)
    series: dict[str, list[Bar]] = {}
    for symbol in symbols:
        raw = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
        bars = [
            Bar(
                timestamp=int(row[0]),
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
                available_at=int(row[0]) + interval_ms,
            )
            for row in raw
        ]
        series[symbol] = [bar for bar in bars if bar.available_at <= now_ms]
    return series


# ─── CYCLE ────────────────────────────────────────────
def _log(path: Path, action: str, now: datetime | None = None, **fields) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": iso(now), "action": action, **fields}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _append_journal(
    path: Path,
    position: dict,
    trade: dict,
    symbol: str,
    market: str = "crypto",
    now: datetime | None = None,
    thesis: str = "tsmom",
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.is_file()
    row = {
        "id": f"auto-{int((now or utcnow()).timestamp())}-{symbol.replace('/', '')}",
        "opened_at": position.get("opened_at", ""),
        "closed_at": iso(now),
        "symbol": symbol,
        "market": market,
        "side": "long",
        "qty": trade["qty"],
        "entry": position["entry_price"],
        "exit": trade["price"],
        "fees": float(position.get("entry_fee", 0.0)) + float(trade.get("fee", 0.0)),
        "stop": position.get("stop", ""),
        "target": position.get("target", ""),
        "risk_pct": "",
        "thesis": thesis,
        "notes": trade.get("reason", ""),
    }
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=JOURNAL_HEADER)
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def notify(title: str, message: str) -> None:
    topic = env("CLIPTAP_NTFY_TOPIC")
    if not topic:
        return
    try:
        import requests

        requests.post(
            f"https://ntfy.sh/{topic}",
            json={"topic": topic, "title": title, "message": message, "priority": "default"},
            timeout=10,
        )
    except Exception:  # noqa: BLE001 - notifications must never break trading
        pass


def _fetch_live_funding(symbol: str, start_ms: int, end_ms: int) -> dict[int, float]:
    """Fetch recent perpetual funding rates from Binance public REST (no keys)."""
    native = symbol.replace("/", "").upper()
    url = f"{FUNDING_API}?symbol={native}&startTime={start_ms}&endTime={end_ms}&limit=100"
    request = urllib.request.Request(url, headers={"User-Agent": "autotrader-trader/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            rows = json.loads(response.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return {}
    if not isinstance(rows, list):
        return {}
    rates: dict[int, float] = {}
    for row in rows:
        try:
            rates[int(row["fundingTime"])] = float(row["fundingRate"])
        except (KeyError, TypeError, ValueError):
            continue
    return rates


def load_funding_history(symbols: list[str], directory: Path | None = None, fetch_live: bool = True) -> dict[str, dict[int, float]]:
    """Merge local funding CSVs with recent Binance funding events for live filters."""
    folder = Path(directory or FUNDING_DIR)
    now_ms = int(time.time() * 1000)
    out: dict[str, dict[int, float]] = {}
    for symbol in symbols:
        path = folder / f"{symbol.replace('/', '').upper()}.csv"
        rates = load_funding(path) if path.is_file() else {}
        if fetch_live:
            rates = {**rates, **_fetch_live_funding(symbol, now_ms - 3 * 86_400_000, now_ms)}
        out[symbol] = rates
    return out


def _base_tsmom_params(config: TraderConfig) -> TsmomParams:
    return TsmomParams(
        lookbacks=config.lookbacks,
        vol_window=config.vol_window,
        vol_target=config.vol_target,
        periods_per_year=365.0 if config.interval == "1d" else 8760.0,
        max_weight=config.max_weight,
    )


def _overlay_params(config: TraderConfig) -> TsmomOverlayParams:
    return TsmomOverlayParams(
        lookbacks=config.lookbacks,
        vol_window=config.vol_window,
        target_vol=config.vol_target,
        periods_per_year=365.0 if config.interval == "1d" else 8760.0,
        max_weight=config.max_weight,
        max_total_weight=config.max_total_weight,
    )


def _ensure_macro_cache(data_dir: Path, now: datetime | None = None) -> None:
    today = (now or utcnow()).date()
    paths = [data_dir / "klines" / "stocks" / symbol / "1d.csv" for symbol in MACRO_SYMBOLS]
    fresh = all(
        path.is_file()
        and datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).date() >= today
        for path in paths
    )
    if fresh:
        return
    report = sync_stock_history(
        list(MACRO_SYMBOLS), data_dir, "2008-01-01", today.isoformat(), refresh=True
    )
    errors = {symbol: value for symbol, value in report.items() if isinstance(value, str)}
    if errors and any(not path.is_file() for path in paths):
        raise RuntimeError(f"no se pudo actualizar el cache macro: {errors}")


def _build_macro_strategy(
    config: TraderConfig,
    data_dir: Path | None = None,
    refresh: bool = True,
    now: datetime | None = None,
) -> MacroRegimePortfolioStrategy:
    directory = Path(data_dir or DATA_DIR)
    if refresh:
        _ensure_macro_cache(directory, now=now)
    spy_trend = load_trend_by_day(directory / "klines" / "stocks" / "SPY" / "1d.csv", 200)
    uup_trend = load_trend_by_day(directory / "klines" / "stocks" / "UUP" / "1d.csv", 200)
    params = MacroRegimeParams(
        vol_window=config.vol_window,
        vol_target=config.vol_target,
        periods_per_year=365.0,
        max_weight=config.max_weight,
        max_total_weight=config.max_total_weight,
    )
    return MacroRegimePortfolioStrategy(config.symbols, spy_trend, uup_trend, params)


def build_strategy(config: TraderConfig):
    if config.strategy == "macro":
        return _build_macro_strategy(config)
    base_params = _base_tsmom_params(config)
    if config.strategy == "tsmom":
        return Tsmom(config.symbols, base_params)
    if config.strategy == "overlay":
        return TsmomPortfolioOverlay(config.symbols, _overlay_params(config))
    funding_by_symbol = load_funding_history(config.symbols)
    funding_params = TsmomFundingParams(
        threshold=config.funding_threshold,
        exposure_multiplier=config.funding_multiplier,
    )
    if config.strategy == "funding":
        return TsmomFundingFilter(
            config.symbols,
            base_params=base_params,
            funding_by_symbol=funding_by_symbol,
            params=funding_params,
        )
    if config.strategy == "combined":
        return TsmomOverlayFunding(
            config.symbols,
            overlay_params=_overlay_params(config),
            funding_by_symbol=funding_by_symbol,
            funding_params=funding_params,
        )
    raise SystemExit(f"estrategia desconocida: {config.strategy}")


def run_cycle(
    venue,
    feed: Callable[[list[str], str], dict[str, list[Bar]]],
    config: TraderConfig,
    paths: Paths | None = None,
    strategy: Tsmom | None = None,
    now: datetime | None = None,
) -> dict:
    paths = paths or Paths()
    strategy = strategy or build_strategy(config)
    actions: list[dict] = []
    today = (now or utcnow()).date().isoformat()

    series = feed(config.symbols, config.interval)
    series = {symbol: bars for symbol, bars in series.items() if bars}
    if not series:
        return {"actions": [], "equity": None, "blocked": ["sin datos"]}

    timeline, aligned = align_bars(series)
    prices = {symbol: aligned[symbol][-1].close for symbol in aligned}
    equity = venue.equity(prices)
    if hasattr(venue, "roll_day"):
        venue.roll_day(equity, today)
        venue.update_peak(equity)

    # 1. Paper stops and targets (live positions are protected by risk_engine).
    if config.use_stops:
        for symbol, position in list(venue.positions().items()):
            price = prices.get(symbol)
            if price is None:
                continue
            stop = position.get("stop")
            target = position.get("target")
            reason = ""
            if stop is not None and price <= float(stop):
                reason = "stop"
            elif target is not None and price >= float(target):
                reason = "target"
            if not reason:
                continue
            if config.dry_run:
                actions.append({"type": "sell", "symbol": symbol, "reason": reason, "qty": position["qty"], "dry_run": True})
                continue
            trade = venue.sell(symbol, float(position["qty"]), price, reason=reason)
            if trade:
                _append_journal(paths.journal, position, trade, symbol, now=now, thesis=config.strategy)
                _log(paths.log, "close", now=now, symbol=symbol, reason=reason, price=price, qty=trade["qty"], pnl=round(trade["pnl"], 2))
                actions.append({"type": "sell", "symbol": symbol, "reason": reason, "qty": trade["qty"]})
                notify(f"Venta {symbol}", f"{reason} @ {price:.6g} · PnL {trade['pnl']:+.2f}")

    equity = venue.equity(prices)

    # 2. New targets.
    history = HistoryView(aligned, len(timeline) - 1)
    target_weights = strategy(history)

    state = getattr(venue, "state", None)
    day_start = float(state.get("day_start_equity", equity)) if isinstance(state, dict) else equity
    peak = float(state.get("equity_peak", equity)) if isinstance(state, dict) else equity
    # Policy: 15% drawdown in paper, 10% before real capital.
    drawdown_limit = 10.0 if isinstance(venue, CcxtVenue) else config.drawdown_limit_pct
    gates = entry_gates(
        equity=equity,
        day_start_equity=day_start,
        peak_equity=peak,
        journal_path=paths.journal,
        halt_path=paths.halt,
        drawdown_limit_pct=drawdown_limit,
        today=today,
    )

    for symbol in config.symbols:
        price = prices.get(symbol)
        if price is None:
            continue
        position = venue.positions().get(symbol)
        current = float(position["qty"]) * price if position else 0.0
        target = float(target_weights.get(symbol, 0.0)) * equity
        delta = target - current

        if delta < -config.rebalance_threshold * equity and position:
            qty = min(float(position["qty"]), -delta / price)
            if config.dry_run:
                actions.append({"type": "sell", "symbol": symbol, "reason": "rebalance", "qty": qty, "dry_run": True})
                continue
            trade = venue.sell(symbol, qty, price, reason="rebalance")
            if trade:
                if trade.get("closed"):
                    _append_journal(paths.journal, position, trade, symbol, now=now, thesis=config.strategy)
                _log(paths.log, "sell", now=now, symbol=symbol, qty=qty, price=price, reason="rebalance")
                actions.append({"type": "sell", "symbol": symbol, "reason": "rebalance", "qty": qty})
                notify(f"Venta {symbol}", f"rebalance @ {price:.6g}")
        elif delta > config.rebalance_threshold * equity:
            if gates:
                _log(paths.log, "blocked", now=now, symbol=symbol, reasons=gates)
                continue
            if config.dry_run:
                actions.append({"type": "buy", "symbol": symbol, "qty": delta / price, "dry_run": True})
                continue
            stop = price * (1 - config.stop_pct / 100) if config.use_stops else None
            target_price = price * (1 + config.stop_pct * config.target_r / 100) if config.use_stops else None
            trade = venue.buy(symbol, delta, price, stop=stop, target=target_price, now=now)
            if trade:
                _log(paths.log, "buy", now=now, symbol=symbol, qty=trade["qty"], price=trade["price"], stop=stop, target=target_price)
                actions.append({"type": "buy", "symbol": symbol, "qty": trade["qty"]})
                stop_text = f"{stop:.6g}" if stop is not None else "no-stop"
                target_text = f"{target_price:.6g}" if target_price is not None else "no-target"
                notify(
                    f"Compra {symbol}",
                    f"@ {trade['price']:.6g} · stop {stop_text} · target {target_text}",
                )

    if hasattr(venue, "save") and not config.dry_run:
        venue.save()
    return {"actions": actions, "equity": equity, "blocked": gates, "targets": target_weights}


# ─── CLI ──────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Executor autónomo de estrategias.")
    parser.add_argument("command", nargs="?", default="once", choices=("once", "run"))
    parser.add_argument("--once", action="store_true", help="alias de 'once'")
    parser.add_argument("--interval-seconds", type=int, default=3600)
    parser.add_argument("--venue", choices=("paper", "ccxt"), default="paper")
    parser.add_argument(
        "--strategy",
        choices=(*PAPER_STRATEGIES, "all"),
        default="tsmom",
        help="variante de estrategia paper (all corre las 4 en libros separados)",
    )
    parser.add_argument("--symbols", default="BTC/USDT,ETH/USDT,SOL/USDT,BNB/USDT")
    parser.add_argument("--interval", choices=("1h", "4h", "1d"), default="1d")
    parser.add_argument("--equity", type=float, default=10_000.0)
    parser.add_argument("--fee", type=float, default=0.001)
    parser.add_argument("--slippage", type=float, default=0.0005)
    parser.add_argument("--stop-pct", type=float, default=8.0)
    parser.add_argument("--target-r", type=float, default=2.0)
    parser.add_argument("--vol-target", type=float, default=0.10)
    parser.add_argument("--max-weight", type=float, default=0.5)
    parser.add_argument("--max-total-weight", type=float, default=1.0)
    parser.add_argument("--funding-threshold", type=float, default=0.0003)
    parser.add_argument("--funding-multiplier", type=float, default=0.5)
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    load_env()
    args = build_parser().parse_args(argv)
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]
    strategies = list(PAPER_STRATEGIES) if args.strategy == "all" else [args.strategy]
    if args.venue == "ccxt" and any(strategy != "tsmom" for strategy in strategies):
        print("error: las variantes overlay/funding/combined están en paper solamente", file=sys.stderr)
        return 1

    runners = []
    for strategy in strategies:
        config = TraderConfig(
            strategy=strategy,
            symbols=symbols,
            interval=args.interval,
            initial_equity=args.equity,
            fee_rate=args.fee,
            slippage=args.slippage,
            stop_pct=args.stop_pct,
            target_r=args.target_r,
            vol_target=args.vol_target,
            max_weight=args.max_weight,
            max_total_weight=args.max_total_weight,
            funding_threshold=args.funding_threshold,
            funding_multiplier=args.funding_multiplier,
            venue=args.venue,
            dry_run=args.dry_run,
            use_stops=strategy != "macro",
            rebalance_threshold=0.02 if strategy == "macro" else 0.01,
        )
        paths = paths_for(strategy)
        if args.venue == "paper":
            venue = PaperVenue(
                paths.paper_file(),
                initial_equity=config.initial_equity,
                fee_rate=config.fee_rate,
                slippage=config.slippage,
            )
        else:
            venue = CcxtVenue(fee_rate=config.fee_rate, slippage=config.slippage)
        runners.append((config, paths, venue))

    while True:
        for config, paths, venue in runners:
            prefix = f"[{config.strategy}] " if len(runners) > 1 else ""
            try:
                outcome = run_cycle(venue, ccxt_feed, config, paths=paths)
            except Exception as exc:  # noqa: BLE001 - keep other paper books running
                print(f"{prefix}[{iso()}] error: {type(exc).__name__}: {exc}")
                continue
            print(
                f"{prefix}[{iso()}] equity={outcome['equity']} "
                f"acciones={len(outcome['actions'])} bloqueos={outcome['blocked']}"
            )
            for action in outcome["actions"]:
                print(
                    f"  {prefix}{action['type']} {action['symbol']} {action.get('reason', '')} "
                    f"qty={action.get('qty', 0):.8g}"
                )
        if args.venue == "paper" and not args.dry_run:
            try:
                import portfolio_paper

                portfolio = portfolio_paper.run_once()
                print(
                    f"[portfolio] [{iso()}] equity={portfolio['equity']:.2f} "
                    f"rebalanced={portfolio['rebalanced']}"
                )
            except Exception as exc:  # noqa: BLE001 - portfolio tracker must not stop sleeves
                print(f"[portfolio] [{iso()}] error: {type(exc).__name__}: {exc}")
        if args.command != "run":
            break
        time.sleep(args.interval_seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
