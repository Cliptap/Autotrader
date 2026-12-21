"""Agent-consensus long-only signal for the research harness.

Measures whether several distinct agents publishing BUY on the same ticker in a
short window predicts returns after costs. This is a *filtered signal* research
strategy, not auto-copy: weights are fixed at 20% per active ticker and fills go
through the normal engine (next open, fees and slippage).

Point-in-time rule: on bar date D only items dated <= D are used. Decisions are
assumed observable at the end of their publication day and execute at the next
bar open.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Iterable

from research.engine import History


@dataclass(frozen=True)
class ConsensusParams:
    window_days: int = 5
    min_agents: int = 2
    max_positions: int = 5
    position_weight: float = 0.20


@dataclass(frozen=True)
class ConsensusEvent:
    day: date
    ticker: str
    side: str  # buy | sell
    agent: str


def events_from_items(items: Iterable) -> list[ConsensusEvent]:
    """Convert normalized FeedItem-like objects into consensus events."""
    events: list[ConsensusEvent] = []
    for item in items:
        side = str(getattr(item, "side", "") or "").strip().lower()
        if side not in ("buy", "sell"):
            continue
        ts = str(getattr(item, "ts", "") or "")
        try:
            day = date.fromisoformat(ts[:10])
        except ValueError:
            continue
        agent = str(getattr(item, "author", "") or f"{getattr(item, 'source', 'unknown')}:{getattr(item, 'item_id', len(events))}")
        for symbol in getattr(item, "symbols", None) or []:
            ticker = str(symbol).strip().upper()
            if ticker:
                events.append(ConsensusEvent(day=day, ticker=ticker, side=side, agent=agent))
    events.sort(key=lambda event: (event.day, event.ticker, event.side, event.agent))
    return events


class AgentConsensus:
    def __init__(self, events: Iterable[ConsensusEvent], params: ConsensusParams | None = None):
        self.params = params or ConsensusParams()
        self.events = sorted(events, key=lambda event: event.day)
        self._cache: dict[date, dict[str, tuple[int, int]]] = {}

    def signals_for_day(self, day: date) -> dict[str, tuple[int, int]]:
        """Active consensus signals at ``day``: ticker -> (buy agents, sell agents)."""
        cached = self._cache.get(day)
        if cached is not None:
            return cached
        start = day - timedelta(days=self.params.window_days - 1)
        buyers: dict[str, set[str]] = defaultdict(set)
        sellers: dict[str, set[str]] = defaultdict(set)
        for event in self.events:
            if event.day > day:
                break
            if event.day < start:
                continue
            if event.side == "buy":
                buyers[event.ticker].add(event.agent)
            elif event.side == "sell":
                sellers[event.ticker].add(event.agent)
        signals: dict[str, tuple[int, int]] = {}
        for ticker, buy_agents in buyers.items():
            sell_agents = sellers.get(ticker, set())
            if len(buy_agents) >= self.params.min_agents and len(buy_agents) > len(sell_agents):
                signals[ticker] = (len(buy_agents), len(sell_agents))
        self._cache[day] = signals
        return signals

    def active_tickers(self, day: date, available: set[str] | None = None) -> list[str]:
        signals = self.signals_for_day(day)
        if available is not None:
            signals = {ticker: counts for ticker, counts in signals.items() if ticker in available}
        ordered = sorted(
            signals,
            key=lambda ticker: (-(signals[ticker][0] - signals[ticker][1]), -signals[ticker][0], ticker),
        )
        return ordered[: self.params.max_positions]

    def __call__(self, history: History) -> dict[str, float]:
        day = datetime.fromtimestamp(history.timestamp / 1000, tz=timezone.utc).date()
        tickers = self.active_tickers(day, set(history.symbols()))
        return {ticker: self.params.position_weight for ticker in tickers}
