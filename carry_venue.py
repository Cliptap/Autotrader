"""Paper two-leg venue: spot long + perpetual short, margin checks and reconciliation.

This is a paper/simulation ledger for a delta-neutral funding-carry sleeve. It
does not place real orders. Prices are supplied by the caller (spot and perp
marks); fee/slippage/margin assumptions are explicit fields so a future live
adapter can share the same account math.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_STATE = ROOT / "state" / "carry_paper.json"


def _iso(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")


@dataclass
class LegFinding:
    kind: str
    severity: str  # error | warn | info
    subject: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


class CarryPaperVenue:
    def __init__(
        self,
        path: Path | str = DEFAULT_STATE,
        initial_equity: float = 10_000.0,
        spot_fee: float = 0.0010,
        perp_fee: float = 0.0005,
        spot_slippage: float = 0.0002,
        perp_slippage: float = 0.0002,
        initial_margin_rate: float = 0.20,
        maintenance_margin_rate: float = 0.10,
        liquidation_fee: float = 0.005,
    ):
        self.path = Path(path)
        self.spot_fee = spot_fee
        self.perp_fee = perp_fee
        self.spot_slippage = spot_slippage
        self.perp_slippage = perp_slippage
        self.initial_margin_rate = initial_margin_rate
        self.maintenance_margin_rate = maintenance_margin_rate
        self.liquidation_fee = liquidation_fee
        self.state = self._load(initial_equity)

    def _load(self, initial_equity: float) -> dict[str, Any]:
        if self.path.is_file():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError):
                pass
        return {
            "cash": float(initial_equity),
            "spot": {},
            "perp": {},
            "funding_collected": 0.0,
            "equity_peak": float(initial_equity),
            "updated_at": _iso(),
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.state["updated_at"] = _iso()
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def equity(self, spot_prices: dict[str, float], perp_prices: dict[str, float]) -> float:
        total = float(self.state.get("cash", 0.0))
        for symbol, position in (self.state.get("spot") or {}).items():
            total += float(position["qty"]) * float(spot_prices.get(symbol, position.get("entry_price", 0.0)))
        for symbol, position in (self.state.get("perp") or {}).items():
            mark = float(perp_prices.get(symbol, position.get("entry_price", 0.0)))
            total += float(position["qty"]) * (float(position["entry_price"]) - mark)
        return total

    def margin_status(self, spot_prices: dict[str, float], perp_prices: dict[str, float]) -> dict[str, Any]:
        equity = self.equity(spot_prices, perp_prices)
        perp_notional = 0.0
        for symbol, position in (self.state.get("perp") or {}).items():
            mark = float(perp_prices.get(symbol, position.get("entry_price", 0.0)))
            perp_notional += float(position["qty"]) * mark
        initial_required = self.initial_margin_rate * perp_notional
        maintenance_required = self.maintenance_margin_rate * perp_notional
        ratio = equity / perp_notional if perp_notional > 0 else float("inf")
        return {
            "equity": equity,
            "perp_notional": perp_notional,
            "initial_required": initial_required,
            "maintenance_required": maintenance_required,
            "margin_ratio": ratio,
            "breach": equity < maintenance_required or equity <= 0,
            "margin_call": equity < initial_required,
        }

    def open_pair(
        self,
        symbol: str,
        notional: float,
        spot_price: float,
        perp_price: float,
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        symbol = symbol.upper()
        if symbol in (self.state.get("spot") or {}) or symbol in (self.state.get("perp") or {}):
            return None
        if notional <= 0 or spot_price <= 0 or perp_price <= 0:
            return None
        qty = notional / perp_price
        spot_fill = spot_price * (1.0 + self.spot_slippage)
        perp_fill = perp_price * (1.0 - self.perp_slippage)
        spot_cost = qty * spot_fill
        spot_fee = spot_cost * self.spot_fee
        perp_fee = qty * perp_fill * self.perp_fee
        total = spot_cost + spot_fee + perp_fee
        cash = float(self.state.get("cash", 0.0))
        if total > cash:
            return None
        projected_equity = cash - total + qty * spot_fill
        if projected_equity < self.initial_margin_rate * (qty * perp_fill):
            return None
        self.state["cash"] = cash - total
        self.state.setdefault("spot", {})[symbol] = {
            "qty": qty,
            "entry_price": spot_fill,
            "entry_fee": spot_fee,
            "opened_at": _iso(now),
        }
        self.state.setdefault("perp", {})[symbol] = {
            "qty": qty,
            "entry_price": perp_fill,
            "entry_fee": perp_fee,
            "opened_at": _iso(now),
        }
        self.state["equity_peak"] = max(float(self.state.get("equity_peak", projected_equity)), projected_equity)
        return {
            "symbol": symbol,
            "qty": qty,
            "spot_price": spot_fill,
            "perp_price": perp_fill,
            "spot_fee": spot_fee,
            "perp_fee": perp_fee,
        }

    def accrue_funding(self, symbol: str, rate: float, perp_price: float) -> float:
        position = (self.state.get("perp") or {}).get(symbol.upper())
        if not position:
            return 0.0
        amount = float(position["qty"]) * float(perp_price) * float(rate)
        self.state["cash"] = float(self.state.get("cash", 0.0)) + amount
        self.state["funding_collected"] = float(self.state.get("funding_collected", 0.0)) + amount
        return amount

    def rebalance_pair(
        self,
        symbol: str,
        target_notional: float,
        spot_price: float,
        perp_price: float,
        band: float = 0.05,
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Adjust both legs so the perp notional equals ``target_notional``.

        Keeps the pair delta-neutral (spot qty == perp qty) and only trades when
        the relative qty deviation exceeds ``band``. Symmetric: trims when the
        position is too large (realizes spot proceeds + perp PnL) and adds when
        it is too small (buys spot, re-averages the short perp entry). Returns a
        trade dict, or ``None`` when no trade is needed or it cannot be filled.
        """
        symbol = symbol.upper()
        spot_position = (self.state.get("spot") or {}).get(symbol)
        perp_position = (self.state.get("perp") or {}).get(symbol)
        if not spot_position or not perp_position:
            return None
        if target_notional <= 0 or spot_price <= 0 or perp_price <= 0:
            return None
        qty = float(spot_position["qty"])
        target_qty = target_notional / perp_price
        if qty <= 0 or abs(target_qty - qty) / qty <= band:
            return None
        delta = target_qty - qty
        cash = float(self.state.get("cash", 0.0))
        if delta < 0:
            reduce = -delta
            spot_sell = spot_price * (1.0 - self.spot_slippage)
            spot_proceeds = reduce * spot_sell
            spot_fee = spot_proceeds * self.spot_fee
            perp_buy = perp_price * (1.0 + self.perp_slippage)
            perp_pnl = reduce * (float(perp_position["entry_price"]) - perp_buy)
            perp_fee = reduce * perp_buy * self.perp_fee
            cash += spot_proceeds - spot_fee + perp_pnl - perp_fee
            fees = spot_fee + perp_fee
            perp_entry = float(perp_position["entry_price"])
        else:
            add = delta
            spot_buy = spot_price * (1.0 + self.spot_slippage)
            spot_cost = add * spot_buy
            spot_fee = spot_cost * self.spot_fee
            perp_sell = perp_price * (1.0 - self.perp_slippage)
            perp_fee = add * perp_sell * self.perp_fee
            if spot_cost + spot_fee + perp_fee > cash:
                return None
            new_qty = qty + add
            perp_entry = (qty * float(perp_position["entry_price"]) + add * perp_sell) / new_qty
            cash -= spot_cost + spot_fee + perp_fee
            fees = spot_fee + perp_fee
        self.state["cash"] = cash
        self.state["spot"][symbol]["qty"] = target_qty
        self.state["perp"][symbol]["qty"] = target_qty
        self.state["perp"][symbol]["entry_price"] = perp_entry
        return {
            "symbol": symbol,
            "side": "reduce" if delta < 0 else "increase",
            "delta_qty": delta,
            "qty": target_qty,
            "spot_price": spot_price,
            "perp_price": perp_price,
            "fees": fees,
            "rebalanced_at": _iso(now),
        }

    def close_pair(
        self,
        symbol: str,
        spot_price: float,
        perp_price: float,
        liquidation: bool = False,
        reason: str = "",
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        symbol = symbol.upper()
        spot_position = (self.state.get("spot") or {}).get(symbol)
        perp_position = (self.state.get("perp") or {}).get(symbol)
        if not spot_position or not perp_position:
            return None
        qty = float(spot_position["qty"])
        spot_sell = spot_price * (1.0 - self.spot_slippage)
        spot_proceeds = qty * spot_sell
        spot_fee = spot_proceeds * self.spot_fee
        perp_buy = perp_price * (1.0 + self.perp_slippage)
        perp_pnl = qty * (float(perp_position["entry_price"]) - perp_buy)
        perp_fee = qty * perp_buy * self.perp_fee
        liquidation_fee = qty * perp_price * self.liquidation_fee if liquidation else 0.0
        net = spot_proceeds - spot_fee + perp_pnl - perp_fee - liquidation_fee
        self.state["cash"] = float(self.state.get("cash", 0.0)) + net
        self.state["spot"].pop(symbol, None)
        self.state["perp"].pop(symbol, None)
        result = {
            "symbol": symbol,
            "qty": qty,
            "spot_proceeds": spot_proceeds - spot_fee,
            "perp_pnl": perp_pnl - perp_fee,
            "liquidation_fee": liquidation_fee,
            "net_cash": net,
            "liquidation": liquidation,
            "reason": reason or ("liquidation" if liquidation else "close"),
            "closed_at": _iso(now),
        }
        return result

    def liquidate_all(
        self, spot_prices: dict[str, float], perp_prices: dict[str, float], reason: str = "margin"
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for symbol in list((self.state.get("spot") or {}).keys()):
            spot_price = float(spot_prices.get(symbol, 0.0))
            perp_price = float(perp_prices.get(symbol, 0.0))
            if spot_price > 0 and perp_price > 0:
                closed = self.close_pair(symbol, spot_price, perp_price, liquidation=True, reason=reason)
                if closed:
                    results.append(closed)
        return results


def reconcile_two_leg(
    state: dict[str, Any],
    spot_balances: dict[str, float],
    perp_short_qty: dict[str, float],
    tolerance: float = 1e-8,
) -> list[LegFinding]:
    """Compare a carry state's spot and perp legs against venue snapshots.

    ``spot_balances`` and ``perp_short_qty`` are positive base-asset quantities
    (spot long / perp short). Missing venue symbols are treated as zero.
    """
    findings: list[LegFinding] = []
    expected_spot = {str(s).upper(): float(p.get("qty", 0.0)) for s, p in (state.get("spot") or {}).items()}
    expected_perp = {str(s).upper(): float(p.get("qty", 0.0)) for s, p in (state.get("perp") or {}).items()}
    actual_spot = {str(s).upper(): float(q or 0.0) for s, q in (spot_balances or {}).items()}
    actual_perp = {str(s).upper(): float(q or 0.0) for s, q in (perp_short_qty or {}).items()}
    symbols = sorted(set(expected_spot) | set(expected_perp) | set(actual_spot) | set(actual_perp))

    def compare(
        leg: str,
        expected: dict[str, float],
        actual: dict[str, float],
        missing_kind: str,
        extra_kind: str,
        mismatch_kind: str,
    ) -> None:
        for symbol in symbols:
            exp = expected.get(symbol, 0.0)
            act = actual.get(symbol, 0.0)
            if abs(exp) <= tolerance and abs(act) <= tolerance:
                continue
            subject = f"{leg}:{symbol}"
            if abs(exp) > tolerance and abs(act) <= tolerance:
                findings.append(LegFinding(missing_kind, "error", subject, f"esperado {exp:g}; venue 0"))
            elif abs(act) > tolerance and abs(exp) <= tolerance:
                findings.append(LegFinding(extra_kind, "error", subject, f"venue tiene {act:g} sin estado local"))
            elif abs(act - exp) > max(tolerance, abs(exp) * 1e-5):
                findings.append(
                    LegFinding(mismatch_kind, "error", subject, f"local {exp:g} vs venue {act:g}")
                )

    compare("spot", expected_spot, actual_spot, "spot_missing_at_venue", "spot_extra_at_venue", "spot_qty_mismatch")
    compare("perp", expected_perp, actual_perp, "perp_missing_at_venue", "perp_extra_at_venue", "perp_qty_mismatch")

    for symbol in symbols:
        exp_s = expected_spot.get(symbol, 0.0)
        exp_p = expected_perp.get(symbol, 0.0)
        act_s = actual_spot.get(symbol, 0.0)
        act_p = actual_perp.get(symbol, 0.0)
        if abs(exp_s - exp_p) > max(tolerance, max(abs(exp_s), abs(exp_p)) * 1e-5):
            findings.append(
                LegFinding("leg_imbalance", "error", f"state:{symbol}", f"spot {exp_s:g} vs perp {exp_p:g}")
            )
        if abs(act_s - act_p) > max(tolerance, max(abs(act_s), abs(act_p)) * 1e-5):
            findings.append(
                LegFinding("venue_leg_imbalance", "error", f"venue:{symbol}", f"spot {act_s:g} vs perp {act_p:g}")
            )
    return findings
