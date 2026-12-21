from __future__ import annotations

from datetime import datetime, timezone

from research.engine import Bar, Config, HistoryView, align_bars, run_backtest, scramble_after
from research.strategies.consensus import (
    AgentConsensus,
    ConsensusEvent,
    ConsensusParams,
    events_from_items,
)
from social.models import FeedItem

DAY_MS = 86_400_000


def item(day: str, ticker: str, side: str, agent: str) -> FeedItem:
    return FeedItem(
        source="alpha_bazaar",
        item_id=f"{agent}:{ticker}:{day}",
        kind="decision",
        ts=f"{day}T12:00:00Z",
        author=agent,
        symbols=[ticker],
        side=side,
    )


def event(day: str, ticker: str, side: str, agent: str) -> ConsensusEvent:
    from datetime import date

    return ConsensusEvent(day=date.fromisoformat(day), ticker=ticker, side=side, agent=agent)


def bars_for(days: int, start_day: int = 1) -> list[Bar]:
    base = int(datetime(2026, 10, start_day, tzinfo=timezone.utc).timestamp() * 1000)
    return [
        Bar(
            timestamp=base + index * DAY_MS,
            open=100.0 + index,
            high=101.0 + index,
            low=99.0 + index,
            close=100.0 + index,
            volume=1.0,
            available_at=base + index * DAY_MS + 86_399_999,
        )
        for index in range(days)
    ]


def test_events_from_items_skips_incomplete_and_normalizes():
    items = [
        item("2026-10-14", "kmx", "buy", "a"),
        FeedItem(source="alpha_bazaar", item_id="x", kind="decision", ts="2026-10-14T12:00:00Z", author="b", symbols=["SPY"]),
        FeedItem(source="alpha_bazaar", item_id="y", kind="decision", ts=None, author="c", symbols=["SPY"], side="buy"),
    ]
    events = events_from_items(items)
    assert [(e.ticker, e.side, e.agent) for e in events] == [("KMX", "buy", "a")]


def test_signal_window_expires_and_requires_distinct_agents():
    events = [
        event("2026-10-14", "KMX", "buy", "a"),
        event("2026-10-14", "KMX", "buy", "a"),  # duplicate agent
        event("2026-10-15", "KMX", "buy", "b"),
    ]
    strategy = AgentConsensus(events, ConsensusParams(window_days=5, min_agents=2))
    from datetime import date

    assert strategy.active_tickers(date(2026, 10, 14)) == []
    assert strategy.active_tickers(date(2026, 10, 15)) == ["KMX"]
    assert strategy.active_tickers(date(2026, 10, 18)) == ["KMX"]  # window 14..18
    assert strategy.active_tickers(date(2026, 10, 19)) == []  # window 15..19 has only b


def test_opposite_sells_invalidate_only_when_not_outnumbered():
    events = [
        event("2026-10-14", "KMX", "buy", "a"),
        event("2026-10-14", "KMX", "buy", "b"),
        event("2026-10-15", "KMX", "sell", "c"),
        event("2026-10-15", "KMX", "sell", "d"),
        event("2026-10-14", "SPY", "buy", "a"),
        event("2026-10-15", "SPY", "buy", "b"),
        event("2026-10-15", "SPY", "sell", "c"),
    ]
    strategy = AgentConsensus(events, ConsensusParams(window_days=5, min_agents=2))
    from datetime import date

    assert strategy.active_tickers(date(2026, 10, 15)) == ["SPY"]


def test_ranking_and_fixed_weight():
    events = []
    for index, ticker in enumerate(["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]):
        events.append(event("2026-10-14", ticker, "buy", "a"))
        events.append(event("2026-10-14", ticker, "buy", "b"))
        for extra in range(index):
            events.append(event("2026-10-14", ticker, "buy", f"x{extra}"))
    strategy = AgentConsensus(events, ConsensusParams(min_agents=2, max_positions=5))
    from datetime import date

    assert strategy.active_tickers(date(2026, 10, 14)) == ["FFF", "EEE", "DDD", "CCC", "BBB"]


def test_strategy_uses_only_events_known_on_the_bar_date():
    bars = bars_for(6)
    timeline, aligned = align_bars({"KMX": bars})
    events = [
        event("2026-10-02", "KMX", "buy", "a"),
        event("2026-10-03", "KMX", "buy", "b"),  # bar 2 date is Oct 3
    ]
    strategy = AgentConsensus(events, ConsensusParams(min_agents=2))
    first_day = datetime.fromtimestamp(bars[0].timestamp / 1000, tz=timezone.utc).date()
    assert first_day.isoformat() == "2026-10-01"
    before = strategy(HistoryView(aligned, 1))  # Oct 2: only agent a visible
    after = strategy(HistoryView(aligned, 2))  # Oct 3: a and b visible
    assert before == {}
    assert after == {"KMX": 0.2}


def test_no_lookahead_with_scrambled_future():
    series = {"KMX": bars_for(15)}
    events = [
        event("2026-10-02", "KMX", "buy", "a"),
        event("2026-10-03", "KMX", "buy", "b"),
        event("2026-10-10", "KMX", "sell", "c"),
        event("2026-10-10", "KMX", "sell", "d"),
    ]
    strategy = AgentConsensus(events, ConsensusParams(min_agents=2))
    config = Config(fee_rate=0.0, slippage=0.0, max_weight=0.2, max_total_weight=1.0)
    original = run_backtest(series, strategy, config)
    cut = 7
    scrambled = run_backtest(scramble_after(series, series["KMX"][cut].timestamp), strategy, config)
    assert original.weights[: cut + 1] == scrambled.weights[: cut + 1]
    assert original.equity[: cut + 1] == scrambled.equity[: cut + 1]
