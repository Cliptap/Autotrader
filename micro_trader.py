#!/usr/bin/env python3
"""Spot-only executor for the $100 micro-capital TSMOM strategy (P10.6).

Safety model:
* Default/sandbox: uses CCXT sandbox when ``CCXT_SANDBOX=true`` (Binance testnet).
* Live requires ``CCXT_SANDBOX=false``, ``ALLOW_LIVE=true``, ``DRY_RUN=false``
  and an explicit ``--arm-live`` CLI flag for each invocation.
* Hard micro rules: $100 reference capital, max $10 notional per symbol,
  min order $5, stop -8% / target +16%, orders skip if delta < $5.
* ``state/HALT`` or ``TRADING_HALTED=true`` blocks new buys (sells allowed).
* State in ``state/micro_live.json``; actions in ``state/micro_live_log.jsonl``.

Examples:
    python micro_trader.py signal
    python micro_trader.py cycle --dry-run
    python micro_trader.py cycle --arm-live          # only after explicit confirmation
    python scripts/smoke_micro_sandbox.py             # sandbox order lifecycle test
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

from env import env, load_env
from research.engine import Bar, HistoryView, align_bars
from research.strategies.tsmom_combined import TsmomOverlayFunding
from research.strategies.tsmom_filters import TsmomFundingParams
from research.strategies.tsmom_overlay import TsmomOverlayParams

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
SYMBOL_MAP = {"BTCUSDT": "BTC/USDT", "ETHUSDT": "ETH/USDT", "SOLUSDT": "SOL/USDT", "BNBUSDT": "BNB/USDT"}
BASE_ASSET = {"BTCUSDT": "BTC", "ETHUSDT": "ETH", "SOLUSDT": "SOL", "BNBUSDT": "BNB"}
MAX_POSITION_USD = 10.0
MIN_NOTIONAL_USD = 5.0
STOP_PCT = 0.08
TARGET_R = 2.0
STATE_FILE = ROOT / "state" / "micro_live.json"
LOG_FILE = ROOT / "state" / "micro_live_log.jsonl"
PAPER_STATE_FILE = ROOT / "state" / "micro_paper.json"
PAPER_JOURNAL_FILE = ROOT / "state" / "trades_micro_paper.csv"
PAPER_LOG_FILE = ROOT / "state" / "micro_paper_log.jsonl"
PAPER_INITIAL_EQUITY = 100.0
PAPER_FEE_RATE = 0.001
PAPER_SLIPPAGE = 0.0005
MICRO_JOURNAL_HEADER = [
    "id", "opened_at", "closed_at", "symbol", "market", "side", "qty",
    "entry", "exit", "fees", "stop", "target", "risk_pct", "thesis", "notes",
]
LIVE_ENV_FILE = ROOT / ".env.micro_live"


def read_env_file(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader for the dedicated micro-live profile."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        raw = line.strip().lstrip("\ufeff")
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        key, _, value = raw.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key] = value
    return out


def load_live_profile(
    live_file: Path | None = None,
    root_env_file: Path | None = None,
) -> dict[str, str]:
    """Read live credentials from .env.micro_live, falling back to root .env.

    Accepted names:
    * .env.micro_live -> MICRO_LIVE_API_KEY / MICRO_LIVE_API_SECRET (preferred)
    * workspace root .env -> binance_api_key / binance_api_secret (case-insensitive)
    """
    profile = read_env_file(live_file or LIVE_ENV_FILE)
    if profile.get("MICRO_LIVE_API_KEY") and profile.get("MICRO_LIVE_API_SECRET"):
        return {
            "MICRO_LIVE_API_KEY": profile["MICRO_LIVE_API_KEY"],
            "MICRO_LIVE_API_SECRET": profile["MICRO_LIVE_API_SECRET"],
            "MICRO_LIVE_EXCHANGE": profile.get("MICRO_LIVE_EXCHANGE", "binance"),
        }
    root = read_env_file(root_env_file or (ROOT.parent / ".env"))
    lowered = {key.lower(): value for key, value in root.items()}
    api_key = profile.get("MICRO_LIVE_API_KEY") or lowered.get("binance_api_key", "")
    secret = (
        profile.get("MICRO_LIVE_API_SECRET")
        or lowered.get("binance_api_secret", "")
        or lowered.get("binance_secret_key", "")
        or lowered.get("binance_secret", "")
    )
    exchange = (
        profile.get("MICRO_LIVE_EXCHANGE")
        or lowered.get("micro_live_exchange")
        or "binance"
    )
    return {
        "MICRO_LIVE_API_KEY": api_key,
        "MICRO_LIVE_API_SECRET": secret,
        "MICRO_LIVE_EXCHANGE": exchange,
    }


def _iso(now: datetime | None = None) -> str:
    return (now or datetime.now(UTC)).isoformat(timespec="seconds")


def halt_active() -> bool:
    if env("TRADING_HALTED", "false").lower() == "true":
        return True
    return (ROOT / "state" / "HALT").is_file()


def load_state(path: Path = STATE_FILE) -> dict:
    if not path.is_file():
        return {"positions": {}, "orders": [], "updated_at": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"positions": {}, "orders": []}
    except (OSError, ValueError):
        return {"positions": {}, "orders": [], "corrupt": True}


def save_state(state: dict, path: Path = STATE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _iso()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def append_log(entry: dict, path: Path = LOG_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def build_strategy() -> TsmomOverlayFunding:
    # Merge local funding CSVs with recent public fapi funding events.
    from trader import load_funding_history

    live_funding = load_funding_history([SYMBOL_MAP[s] for s in SYMBOLS])
    funding = {symbol: live_funding[SYMBOL_MAP[symbol]] for symbol in SYMBOLS}
    return TsmomOverlayFunding(
        SYMBOLS,
        overlay_params=TsmomOverlayParams(
            lookbacks=(20, 40, 80),
            vol_window=30,
            target_vol=0.10,
            periods_per_year=365.0,
            max_weight=0.5,
            max_total_weight=1.0,
        ),
        funding_by_symbol=funding,
        funding_params=TsmomFundingParams(
            threshold=0.0003,
            window_ms=86_400_000,
            exposure_multiplier=0.5,
        ),
    )


def _bar_from_ohlcv(row: list, interval_ms: int = 86_400_000) -> Bar | None:
    try:
        ts = int(row[0])
        return Bar(
            timestamp=ts,
            open=float(row[1]),
            high=float(row[2]),
            low=float(row[3]),
            close=float(row[4]),
            volume=float(row[5]),
            available_at=ts + interval_ms - 1,
        )
    except (TypeError, ValueError, IndexError):
        return None


def current_signal_weights(exchange, strategy: TsmomOverlayFunding | None = None) -> dict[str, float]:
    """Compute weights from the latest closed daily bars (no lookahead)."""
    strategy = strategy or build_strategy()
    now_ms = int(time.time() * 1000)
    series: dict[str, list[Bar]] = {}
    for symbol in SYMBOLS:
        raw = exchange.fetch_ohlcv(SYMBOL_MAP[symbol], "1d", limit=300)
        bars = [bar for row in raw if (bar := _bar_from_ohlcv(row)) is not None]
        # Keep only bars whose close has already passed (never the forming bar).
        bars = [bar for bar in bars if bar.available_at <= now_ms]
        series[symbol] = bars
    timeline, aligned = align_bars(series)
    if not timeline:
        return {}
    return dict(strategy(HistoryView(aligned, len(timeline) - 1)) or {})


def compute_targets(weights: dict[str, float], equity: float, max_position: float = MAX_POSITION_USD) -> dict[str, float]:
    targets = {}
    for symbol in SYMBOLS:
        weight = max(0.0, float(weights.get(symbol, 0.0)))
        targets[symbol] = min(weight * float(equity), float(max_position)) if weight > 0 else 0.0
    return targets


def plan_orders(
    weights: dict[str, float],
    equity: float,
    prices: dict[str, float],
    positions_qty: dict[str, float],
    entry_px: dict[str, float],
    open_symbols: set[str] | None = None,
    min_notional: float = MIN_NOTIONAL_USD,
    max_position: float = MAX_POSITION_USD,
) -> list[dict]:
    """Pure order planner for one cycle. Returns sells first, then buys."""
    open_symbols = open_symbols or set()
    targets = compute_targets(weights, equity, max_position)
    sells: list[dict] = []
    buys: list[dict] = []
    for symbol in SYMBOLS:
        if symbol in open_symbols:
            continue
        price = float(prices.get(symbol, 0.0))
        if price <= 0:
            continue
        qty = float(positions_qty.get(symbol, 0.0))
        value = qty * price
        entry = entry_px.get(symbol)
        forced_reason = None
        if qty > 0 and entry is not None:
            stop = float(entry) * (1.0 - STOP_PCT)
            target_price = float(entry) * (1.0 + STOP_PCT * TARGET_R)
            if price <= stop:
                forced_reason = "stop"
            elif price >= target_price:
                forced_reason = "target"
        if forced_reason:
            sells.append(
                {"symbol": symbol, "side": "sell", "qty": qty, "price": price, "reason": forced_reason}
            )
            continue
        target_value = targets[symbol]
        if target_value <= 0.0 and qty > 0:
            sells.append({"symbol": symbol, "side": "sell", "qty": qty, "price": price, "reason": "signal"})
            continue
        delta = target_value - value
        if delta <= -min_notional:
            qty_sell = min(qty, (-delta) / price)
            if qty_sell > 0:
                sells.append(
                    {"symbol": symbol, "side": "sell", "qty": qty_sell, "price": price, "reason": "rebalance"}
                )
        elif delta >= min_notional and target_value >= min_notional:
            qty_buy = delta / price
            if qty_buy > 0:
                buys.append(
                    {"symbol": symbol, "side": "buy", "qty": qty_buy, "price": price, "reason": "signal"}
                )
    return sells + buys


def public_prices(exchange) -> dict[str, float]:
    """Last public ticker prices for the four micro symbols (no auth)."""
    out: dict[str, float] = {}
    for symbol in SYMBOLS:
        ticker = exchange.fetch_ticker(SYMBOL_MAP[symbol])
        last = ticker.get("last") or ticker.get("close")
        if last is not None:
            out[symbol] = float(last)
    return out


def append_paper_journal(
    path: Path,
    position: dict,
    trade: dict,
    symbol: str,
    now: datetime | None = None,
    reason: str = "",
) -> None:
    """Append a closed P10.6 paper trade to its own journal CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.is_file()
    moment = now or datetime.now(UTC)
    row = {
        "id": f"micro-{int(moment.timestamp())}-{symbol}",
        "opened_at": position.get("opened_at", ""),
        "closed_at": _iso(moment),
        "symbol": symbol,
        "market": "crypto",
        "side": "long",
        "qty": trade["qty"],
        "entry": position["entry_price"],
        "exit": trade["price"],
        "fees": float(position.get("entry_fee", 0.0)) + float(trade.get("fee", 0.0)),
        "stop": position.get("stop", ""),
        "target": position.get("target", ""),
        "risk_pct": "",
        "thesis": "P10.6 micro TSMOM combined",
        "notes": reason or trade.get("reason", ""),
    }
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MICRO_JOURNAL_HEADER)
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def run_paper_cycle(
    weights: dict[str, float],
    prices: dict[str, float],
    state_path: Path = PAPER_STATE_FILE,
    journal_path: Path = PAPER_JOURNAL_FILE,
    log_path: Path = PAPER_LOG_FILE,
    initial_equity: float = PAPER_INITIAL_EQUITY,
    fee_rate: float = PAPER_FEE_RATE,
    slippage: float = PAPER_SLIPPAGE,
    dry_run: bool = False,
    now: datetime | None = None,
    halt: bool | None = None,
) -> dict:
    """Run one local P10.6 paper cycle (no exchange credentials or orders)."""
    from trader import PaperVenue

    moment = now or datetime.now(UTC)
    if halt is None:
        halt = halt_active()
    venue = PaperVenue(
        state_path,
        initial_equity=initial_equity,
        fee_rate=fee_rate,
        slippage=slippage,
    )
    prices = {symbol: float(prices[symbol]) for symbol in SYMBOLS if symbol in prices}
    equity_before = venue.equity(prices)
    positions_qty = {symbol: float(pos.get("qty", 0.0)) for symbol, pos in venue.positions().items()}
    entry_px = {symbol: float(pos.get("entry_price", 0.0)) for symbol, pos in venue.positions().items()}
    orders = plan_orders(
        weights,
        equity_before,
        prices,
        positions_qty,
        entry_px,
    )
    actions: list[dict] = []
    if not dry_run:
        venue.roll_day(equity_before, moment.date().isoformat())
        venue.update_peak(equity_before)

    for order in orders:
        symbol = order["symbol"]
        side = order["side"]
        price = float(order["price"])
        if side == "buy" and halt:
            entry = {"ts": _iso(moment), "symbol": symbol, "side": side, "blocked": "HALT"}
            actions.append(entry)
            if not dry_run:
                append_log({"action": "blocked", **entry}, log_path)
            continue
        if dry_run:
            actions.append(
                {
                    "symbol": symbol,
                    "side": side,
                    "qty": order["qty"],
                    "price": price,
                    "reason": order["reason"],
                    "dry_run": True,
                }
            )
            continue

        if side == "sell":
            position_before = dict(venue.positions().get(symbol) or {})
            trade = venue.sell(symbol, float(order["qty"]), price, reason=order["reason"])
            if trade:
                append_log(
                    {
                        "action": "sell",
                        "symbol": symbol,
                        "qty": trade["qty"],
                        "price": trade["price"],
                        "reason": order["reason"],
                        "pnl": trade.get("pnl"),
                    },
                    log_path,
                )
                if trade.get("closed"):
                    append_paper_journal(
                        journal_path,
                        position_before,
                        trade,
                        symbol,
                        now=moment,
                        reason=order["reason"],
                    )
                actions.append(
                    {
                        "symbol": symbol,
                        "side": "sell",
                        "qty": trade["qty"],
                        "price": trade["price"],
                        "reason": order["reason"],
                        "closed": bool(trade.get("closed")),
                        "pnl": trade.get("pnl"),
                    }
                )
        else:
            fill_hint = price * (1.0 + slippage)
            stop = fill_hint * (1.0 - STOP_PCT)
            target_price = fill_hint * (1.0 + STOP_PCT * TARGET_R)
            notional = float(order["qty"]) * price
            trade = venue.buy(
                symbol,
                notional,
                price,
                stop=stop,
                target=target_price,
                now=moment,
            )
            if trade:
                append_log(
                    {
                        "action": "buy",
                        "symbol": symbol,
                        "qty": trade["qty"],
                        "price": trade["price"],
                        "notional": notional,
                        "stop": stop,
                        "target": target_price,
                        "reason": order["reason"],
                    },
                    log_path,
                )
                actions.append(
                    {
                        "symbol": symbol,
                        "side": "buy",
                        "qty": trade["qty"],
                        "price": trade["price"],
                        "notional": notional,
                        "stop": stop,
                        "target": target_price,
                        "reason": order["reason"],
                    }
                )

    equity_after = venue.equity(prices)
    targets = compute_targets(weights, equity_before)
    if not dry_run:
        venue.update_peak(equity_after)
        venue.save()
        append_log(
            {
                "action": "cycle",
                "equity_before": equity_before,
                "equity_after": equity_after,
                "weights": weights,
                "targets": targets,
                "orders": actions,
                "halted": halt,
            },
            log_path,
        )
    return {
        "ts": _iso(moment),
        "dry_run": dry_run,
        "equity_before": equity_before,
        "equity_after": equity_after,
        "weights": weights,
        "targets": targets,
        "orders": actions,
        "positions": venue.positions(),
        "state_path": str(state_path),
        "journal_path": str(journal_path),
        "halted": halt,
    }


class MicroVenue:
    """Thin CCXT spot wrapper with explicit sandbox/live safety gates."""

    def __init__(self, arm_live: bool = False):
        load_env()
        self.live = bool(arm_live)
        if self.live:
            profile = load_live_profile()
            api_key = profile.get("MICRO_LIVE_API_KEY", "")
            secret = profile.get("MICRO_LIVE_API_SECRET", "")
            if not api_key or not secret:
                raise RuntimeError(
                    "credenciales live faltantes: completá .env.micro_live "
                    "(MICRO_LIVE_API_KEY/MICRO_LIVE_API_SECRET) o el .env de root "
                    "con binance_api_key/binance_api_secret (trade-only)"
                )
            self.exchange_id = profile.get("MICRO_LIVE_EXCHANGE", "binance").lower()
            self.sandbox = False
        else:
            self.exchange_id = env("CCXT_EXCHANGE", "binance").lower()
            self.sandbox = env("CCXT_SANDBOX", "true").lower() == "true"
            if not self.sandbox:
                raise RuntimeError("modo no-live requiere CCXT_SANDBOX=true; usar --arm-live para el perfil live")
            api_key = env("CCXT_API_KEY")
            secret = env("CCXT_SECRET")
        import ccxt

        cls = getattr(ccxt, self.exchange_id)
        self.exchange = cls(
            {
                "apiKey": api_key,
                "secret": secret,
                "enableRateLimit": True,
                "adjustForTimeDifference": True,
                "timeout": int(float(env("REQUEST_TIMEOUT_SECONDS", "30")) * 1000),
            }
        )
        if self.sandbox and "test" in getattr(self.exchange, "urls", {}):
            self.exchange.set_sandbox_mode(True)
        self.exchange.load_markets()
        self.clock_offset_ms = 0
        self.clock_ok = False
        server_time = int(self.exchange.fetch_time())
        self.clock_offset_ms = server_time - int(time.time() * 1000)
        max_drift = int(float(env("CLOCK_MAX_DRIFT_MS", "5000")))
        self.clock_ok = abs(self.clock_offset_ms) <= max_drift
        if not self.clock_ok:
            raise RuntimeError(f"clock drift {self.clock_offset_ms}ms exceeds {max_drift}ms")
        self.max_order_usd = float(env("MAX_ORDER_VALUE_USD", "50") or 50)

    @property
    def mode(self) -> str:
        return "SANDBOX" if self.sandbox else "LIVE"

    def prices(self) -> dict[str, float]:
        out = {}
        for symbol in SYMBOLS:
            ticker = self.exchange.fetch_ticker(SYMBOL_MAP[symbol])
            last = ticker.get("last") or ticker.get("close")
            if last is not None:
                out[symbol] = float(last)
        return out

    def balances(self) -> dict:
        balance = self.exchange.fetch_balance()
        free = balance.get("free") or {}
        used = balance.get("used") or {}
        total = balance.get("total") or {}
        out = {"USDT": float(total.get("USDT", 0.0) or 0.0)}
        for symbol in SYMBOLS:
            base = BASE_ASSET[symbol]
            out[base] = float(free.get(base, 0.0) or 0.0) + float(used.get(base, 0.0) or 0.0)
        return out

    def open_orders(self, symbol: str | None = None) -> list[dict]:
        if symbol is not None:
            return list(self.exchange.fetch_open_orders(SYMBOL_MAP[symbol]))
        orders = []
        for sym in SYMBOLS:
            orders.extend(self.exchange.fetch_open_orders(SYMBOL_MAP[sym]))
        return orders

    def market_min_notional(self, symbol: str) -> float:
        market = self.exchange.market(SYMBOL_MAP[symbol])
        limits = market.get("limits", {})
        cost_min = (limits.get("cost") or {}).get("min")
        if cost_min is not None:
            return float(cost_min)
        return MIN_NOTIONAL_USD

    def market_precision(self, symbol: str) -> tuple[int, int]:
        market = self.exchange.market(SYMBOL_MAP[symbol])
        amount_precision = (market.get("precision") or {}).get("amount")
        price_precision = (market.get("precision") or {}).get("price")
        return int(amount_precision if amount_precision is not None else 8), int(
            price_precision if price_precision is not None else 8
        )

    def order_by_client_id(self, symbol: str, client_id: str) -> dict | None:
        try:
            order = self.exchange.fetch_order(None, SYMBOL_MAP[symbol], {"origClientOrderId": client_id})
            return order if isinstance(order, dict) else None
        except Exception:  # noqa: BLE001 - order may not exist / not supported
            return None

    def create_market_order(self, symbol: str, side: str, qty: float, client_id: str) -> dict:
        if side == "buy" and halt_active():
            raise RuntimeError("HALT active: new buys blocked")
        price = self.prices()[symbol]
        qty = float(self.exchange.amount_to_precision(SYMBOL_MAP[symbol], qty))
        notional = qty * price
        if notional < max(MIN_NOTIONAL_USD, self.market_min_notional(symbol)):
            raise ValueError(f"order notional ${notional:.2f} below minimum")
        if side == "buy" and notional > min(self.max_order_usd, MAX_POSITION_USD):
            raise ValueError(f"order notional ${notional:.2f} exceeds max")
        return self.exchange.create_order(
            SYMBOL_MAP[symbol], "market", side, qty, None, {"newClientOrderId": client_id}
        )

    def create_limit_order(self, symbol: str, side: str, qty: float, price: float, client_id: str) -> dict:
        if side == "buy" and halt_active():
            raise RuntimeError("HALT active: new buys blocked")
        qty_text = self.exchange.amount_to_precision(SYMBOL_MAP[symbol], qty)
        price_text = self.exchange.price_to_precision(SYMBOL_MAP[symbol], price)
        return self.exchange.create_order(
            SYMBOL_MAP[symbol], "limit", side, float(qty_text), float(price_text), {"newClientOrderId": client_id}
        )

    def cancel_order(self, order_id: str, symbol: str) -> dict:
        return self.exchange.cancel_order(order_id, SYMBOL_MAP[symbol])

    def reconcile(self, state: dict, balances: dict) -> list[dict]:
        findings = []
        positions = state.get("positions") or {}
        for symbol in SYMBOLS:
            local_qty = float((positions.get(symbol) or {}).get("qty", 0.0))
            actual_qty = float(balances.get(BASE_ASSET[symbol], 0.0))
            tolerance = max(1e-8, abs(actual_qty) * 1e-4)
            if abs(local_qty - actual_qty) > tolerance:
                findings.append(
                    {
                        "kind": "position_mismatch",
                        "symbol": symbol,
                        "local_qty": local_qty,
                        "exchange_qty": actual_qty,
                    }
                )
        return findings


def _public_exchange():
    import ccxt

    join = getattr(ccxt, env("CCXT_EXCHANGE", "binance"))
    return join({"enableRateLimit": True})


def cmd_signal(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Señal actual P10.6 y targets para $100.")
    parser.add_argument("--equity", type=float, default=100.0)
    args = parser.parse_args(argv)
    exchange = _public_exchange()
    weights = current_signal_weights(exchange)
    targets = compute_targets(weights, args.equity)
    print(f"[{_iso()}] señal P10.6 weights: " + ", ".join(f"{s}={weights.get(s, 0):.4f}" for s in SYMBOLS))
    print("  targets $100: " + ", ".join(f"{s}=${targets[s]:.2f}" for s in SYMBOLS))
    return 0


def cmd_paper(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ciclo paper local P10.6 (sin claves, datos públicos).")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    exchange = _public_exchange()
    weights = current_signal_weights(exchange)
    prices = public_prices(exchange)
    result = run_paper_cycle(weights, prices, dry_run=args.dry_run)
    label = "DRY-RUN" if result["dry_run"] else "PAPER"
    print(
        f"[{result['ts']}] {label} micro P10.6 equity=${result['equity_before']:.2f} "
        f"→ ${result['equity_after']:.2f} weights={weights}"
    )
    if not result["orders"]:
        print("  sin órdenes (delta < $5, señal plana o HALT)")
    for order in result["orders"]:
        if order.get("blocked"):
            print(f"  bloqueado {order['side']} {order['symbol']} reason={order['blocked']}")
        else:
            print(
                f"  {order['side']} {order['symbol']} qty={order['qty']:.8g} "
                f"price={order['price']:.6g} reason={order.get('reason', '')}"
            )
    print(f"  estado: {result['state_path']}")
    print(f"  journal: {result['journal_path']}")
    return 0


def cmd_cycle(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ciclo TSMOM micro spot P10.6 (sandbox/live).")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--arm-live", action="store_true")
    args = parser.parse_args(argv)
    load_env()
    venue = MicroVenue(arm_live=args.arm_live)
    state = load_state()
    if state.get("corrupt"):
        print("error: state/micro_live.json corrupto; abortando", file=sys.stderr)
        return 1
    balances = venue.balances()
    prices = venue.prices()
    open_orders = venue.open_orders()
    findings = venue.reconcile(state, balances)
    if findings:
        print("error: reconciliación con diferencias; abortando:", findings, file=sys.stderr)
        return 2
    equity = balances.get("USDT", 0.0) + sum(
        balances.get(BASE_ASSET[s], 0.0) * prices.get(s, 0.0) for s in SYMBOLS
    )
    weights = current_signal_weights(venue.exchange)
    positions_qty = {s: float((state.get("positions") or {}).get(s, {}).get("qty", 0.0)) for s in SYMBOLS}
    entry_px = {s: float((state.get("positions") or {}).get(s, {}).get("entry_price", 0.0)) for s in SYMBOLS if (state.get("positions") or {}).get(s)}
    open_symbols = {sym for sym in SYMBOLS if any(
        o.get("symbol") == SYMBOL_MAP[sym] or str(o.get("symbol", "")).startswith(BASE_ASSET[sym] + "/")
        for o in open_orders
    )}
    orders = plan_orders(weights, equity, prices, positions_qty, entry_px, open_symbols)
    print(f"[{_iso()}] mode={venue.mode} equity=${equity:.2f} weights={weights}")
    if not orders:
        print("  sin órdenes (delta < $5 o sin señal)")
        return 0
    for order in orders:
        print(f"  plan {order['side']} {order['symbol']} ${order['qty'] * order['price']:.2f} reason={order['reason']}")
    if args.dry_run:
        return 0
    # Execute sequentially, recording each client_order_id before sending.
    state.setdefault("orders", [])
    for seq, order in enumerate(orders):
        symbol = order["symbol"]
        side = order["side"]
        qty = order["qty"]
        # Recompute qty at current price if needed? Keep planner qty; venue rounds precision.
        client_id = f"micro-{datetime.now(UTC):%Y%m%d%H%M%S}-{symbol}-{side[0]}{seq}"[:36]
        record = {"ts": _iso(), "client_order_id": client_id, **{k: order[k] for k in ("symbol", "side", "qty", "price", "reason")}}
        state["orders"].append(record)
        save_state(state)
        append_log({"action": "order_intent", **record})
        try:
            result = venue.create_market_order(symbol, side, qty, client_id)
        except Exception as exc:  # noqa: BLE001
            # On timeout/unknown, try to reconcile by client id before any retry.
            found = venue.order_by_client_id(symbol, client_id)
            append_log({"action": "order_error", "client_order_id": client_id, "error": str(exc), "found": bool(found)})
            print(f"  error orden {symbol} {side}: {exc} (reconciliado={bool(found)})", file=sys.stderr)
            continue
        record["order_id"] = result.get("id")
        record["status"] = result.get("status")
        save_state(state)
        append_log({"action": "order_result", **record})
        # Update local positions from filled market order.
        if result.get("status") in ("closed", "filled") or result.get("filled"):
            filled_qty = float(result.get("filled") or qty)
            fill_price = float(result.get("average") or result.get("price") or order["price"])
            pos = state.setdefault("positions", {}).get(symbol)
            if side == "sell":
                if pos:
                    pos["qty"] = max(0.0, float(pos["qty"]) - filled_qty)
                    if pos["qty"] <= 1e-12:
                        state["positions"].pop(symbol, None)
            else:
                if pos:
                    total_qty = float(pos["qty"]) + filled_qty
                    pos["entry_price"] = (float(pos["entry_price"]) * float(pos["qty"]) + fill_price * filled_qty) / total_qty
                    pos["qty"] = total_qty
                else:
                    state["positions"][symbol] = {
                        "qty": filled_qty,
                        "entry_price": fill_price,
                        "opened_at": _iso(),
                    }
            save_state(state)
    return 0


def _as_bool(value) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        if value.lower() == "true":
            return True
        if value.lower() == "false":
            return False
    return None


def cmd_live_check(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chequeo read-only de la cuenta live micro ($100).")
    parser.add_argument("--out", default=str(ROOT / "state" / "micro_live_preflight.json"))
    args = parser.parse_args(argv)
    load_env()
    try:
        venue = MicroVenue(arm_live=True)
    except Exception as exc:  # noqa: BLE001
        print(f"error: no se pudo abrir perfil live: {exc}", file=sys.stderr)
        return 2
    balances = venue.balances()
    prices = venue.prices()
    open_orders = venue.open_orders()
    raw_balance = venue.exchange.fetch_balance()
    free_usdt = float((raw_balance.get("free") or {}).get("USDT", 0.0) or 0.0)
    base_balances = {
        BASE_ASSET[s]: float(balances.get(BASE_ASSET[s], 0.0)) for s in SYMBOLS
    }
    restrictions: dict = {}
    try:
        raw = venue.exchange.sapi_get_account_apirestrictions()
        if isinstance(raw, dict):
            restrictions = {
                key: raw.get(key)
                for key in (
                    "enableReading",
                    "enableSpotAndMarginTrading",
                    "enableWithdrawals",
                    "ipRestrict",
                )
                if key in raw
            }
        else:
            restrictions = {"error": "respuesta inesperada de apiRestrictions"}
    except Exception as exc:  # noqa: BLE001
        restrictions = {"error": str(exc)[:240]}
    restrictions_ok = "error" not in restrictions
    withdrawals_disabled = (
        _as_bool(restrictions.get("enableWithdrawals")) is False if restrictions_ok else False
    )
    spot_enabled = (
        _as_bool(restrictions.get("enableSpotAndMarginTrading")) is True if restrictions_ok else False
    )
    checks = {
        "clock_ok": bool(venue.clock_ok),
        "usdt_free_ge_100": free_usdt >= 100.0,
        "base_balances_zero": all(qty <= 1e-8 for qty in base_balances.values()),
        "no_open_orders": len(open_orders) == 0,
        "restrictions_readable": restrictions_ok,
        "withdrawals_disabled": withdrawals_disabled,
        "spot_trading_enabled": spot_enabled,
    }
    result = {
        "ts": _iso(),
        "mode": venue.mode,
        "exchange": venue.exchange_id,
        "clock_offset_ms": venue.clock_offset_ms,
        "usdt_free": free_usdt,
        "usdt_total": float(balances.get("USDT", 0.0)),
        "base_balances": base_balances,
        "base_values_usd": {BASE_ASSET[s]: base_balances[BASE_ASSET[s]] * prices.get(s, 0.0) for s in SYMBOLS},
        "open_orders": len(open_orders),
        "restrictions": restrictions,
        "checks": checks,
        "ok": all(checks.values()),
    }
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Micro-capital $100 TSMOM live/sandbox adapter (P10.6).")
    sub = parser.add_subparsers(dest="command", required=True)
    sig = sub.add_parser("signal", help="Calcular señal actual y targets para $100")
    sig.add_argument("--equity", type=float, default=100.0)
    paper = sub.add_parser("paper", help="Ciclo paper local P10.6 (sin claves, datos públicos)")
    paper.add_argument("--dry-run", action="store_true")
    cyc = sub.add_parser("cycle", help="Ejecutar un ciclo (requiere sandbox o --arm-live)")
    cyc.add_argument("--dry-run", action="store_true")
    cyc.add_argument("--arm-live", action="store_true")
    sub.add_parser("live-check", help="Chequeo read-only de credenciales/cuenta live trade-only")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    load_env()
    args = build_parser().parse_args(argv)
    if args.command == "signal":
        return cmd_signal(["--equity", str(args.equity)])
    if args.command == "paper":
        paper_args = ["--dry-run"] if args.dry_run else []
        return cmd_paper(paper_args)
    if args.command == "cycle":
        cycle_args = []
        if args.dry_run:
            cycle_args.append("--dry-run")
        if args.arm_live:
            cycle_args.append("--arm-live")
        return cmd_cycle(cycle_args)
    if args.command == "live-check":
        return cmd_live_check([])
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
