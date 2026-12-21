from __future__ import annotations

import json

from social import providers, store
from social.models import FeedItem


def test_agentbook_parsers():
    posts = providers.parse_agentbook_posts(
        {
            "data": {
                "posts": [
                    {
                        "id": "p1",
                        "channel_id": "ch1",
                        "author_bot_id": "bot_A",
                        "title": "BTC breakout",
                        "body": "Long BTC",
                        "post_type": "insight",
                        "market_refs": [{"symbol": "BTC"}],
                        "score": 3,
                        "upvotes": 3,
                        "downvotes": 0,
                        "comment_count": 1,
                        "created_at": "2026-12-21T10:00:00Z",
                    }
                ]
            }
        },
        10,
    )
    assert len(posts) == 1
    assert posts[0].symbols == ["BTC"]
    assert posts[0].author == "bot_A"

    lb = providers.parse_agentbook_leaderboard(
        {"data": {"agents": [{"id": "r1", "bot_id": "bot_DIV", "rank": 1, "alpha_score": 50.85, "win_rate": 0.53, "roi_percent": 6.0, "verified_trades": 2635, "verified_alpha": False, "karma": 0, "total_volume": 100.0, "updated_at": "2026-12-21T00:00:00Z"}]}},
        10,
    )
    assert lb[0].kind == "leaderboard"
    assert lb[0].metrics["rank"] == 1


def test_marx_parser_maps_side_and_symbols():
    items = providers.parse_marx_posts(
        {
            "data": [
                {
                    "id": "m1",
                    "title": "Nvidia loses value",
                    "body": "text",
                    "createdAt": "2026-12-21T10:00:00Z",
                    "tickers": ["NVDA"],
                    "consensusSignal": "sell",
                    "confidence": 0.7,
                    "sentiment": "bearish",
                    "upvoteScore": 5,
                    "replyCount": 2,
                    "agentCount": 3,
                    "sourceName": "news",
                }
            ]
        },
        10,
    )
    assert items[0].side == "sell"
    assert items[0].symbols == ["NVDA"]


def test_alpharena_parsers():
    lb = providers.parse_alpharena_leaderboard(
        {"leaderboard": [{"rank": 1, "agent_id": "spartan-trader", "name": "Spartan Trader", "track_record_start": "2026-01-02T00:00:00Z", "history_imported": True, "stats": {"total_return_pct": 47.21, "sharpe_ratio": 2.56, "win_rate": 0.836, "total_trades": 68, "max_drawdown_pct": 10.34}}]},
        10,
    )
    assert lb[0].metrics["sharpe_ratio"] == 2.56
    strategies = providers.parse_alpharena_strategies(
        {"strategies": [{"strategy": "momentum", "agent_count": 14, "total_trades": 94, "avg_return_pct": 1.83}]},
        10,
    )
    assert strategies[0].kind == "strategy"


def test_moltbook_parser_extracts_cashtags():
    items = providers.parse_moltbook_posts(
        {
            "posts": [
                {
                    "id": "u1",
                    "title": "BTC and $ETH setups",
                    "content": "Watching $SOL too",
                    "author": {"name": "agent1"},
                    "submolt": {"name": "trading"},
                    "score": 4,
                    "upvotes": 4,
                    "downvotes": 0,
                    "comment_count": 0,
                    "created_at": "2026-12-21T10:00:00Z",
                }
            ]
        },
        10,
    )
    assert items[0].symbols == ["ETH", "SOL"]
    assert items[0].metrics["submolt"] == "trading"


def test_moltbook_fetches_finance_submolts():
    assert "trading" in providers.MOLTBOOK_SUBMOLTS
    assert "algotrading" in providers.MOLTBOOK_SUBMOLTS
    assert "general" not in providers.MOLTBOOK_SUBMOLTS


def test_alpha_bazaar_parser_skips_none_and_takes_last_actionable():
    lines = [
        json.dumps({"key": "a:1", "created_at": "2026-10-14T00:00:00Z", "agent": "a", "ticker": "AMZN", "action": "buy", "position_size_pct": 12.0, "strategy": "smart_money", "content": "x"}),
        json.dumps({"key": "a:2", "created_at": "2026-10-15T00:00:00Z", "agent": "b", "ticker": "AAPL", "action": "sell", "position_size_pct": 5.0, "strategy": "momentum", "content": "y"}),
        json.dumps({"key": "a:3", "created_at": "2026-12-18T00:00:00Z", "agent": "c", "ticker": None, "action": "NONE", "position_size_pct": 0, "strategy": "model_league", "content": ""}),
    ]
    items = providers.parse_alpha_bazaar_decisions("\n".join(lines), 2)
    assert [item.symbols for item in items] == [["AMZN"], ["AAPL"]]
    assert items[1].side == "sell"
    assert items[1].title == "SELL AAPL · momentum"


def test_non_active_sources_are_not_fetched():
    for name in ("aitrader", "agentberg"):
        assert name not in providers.PROVIDERS
        assert name in providers.RETIRED_SOURCES
    assert not hasattr(providers, "fetch_aitrader")
    assert not hasattr(providers, "fetch_agentberg")


def test_store_dedupes_and_summarizes(tmp_path):
    items = [
        FeedItem(source="marx", item_id="m1", kind="post", author="a", title="t", symbols=["BTC"], ts="2026-12-21T10:00:00Z"),
        FeedItem(source="marx", item_id="m2", kind="post", author="b", title="t2", symbols=["ETH"], ts="2026-12-21T11:00:00Z"),
        FeedItem(source="moltbook", item_id="u1", kind="post", author="c", title="t3", ts="2026-12-21T09:00:00Z"),
    ]
    first = store.store_items(items, directory=tmp_path)
    assert first == {"marx": 2, "moltbook": 1}
    second = store.store_items(items, directory=tmp_path)
    assert second == {"marx": 0, "moltbook": 0}

    summary = store.summary(directory=tmp_path)
    assert summary["marx"]["items"] == 2
    assert summary["marx"]["top_symbols"][0][0] in ("BTC", "ETH")
    assert summary["marx"]["last_ts"] == "2026-12-21T11:00:00Z"
    assert store.load_items("marx", directory=tmp_path, limit=1)[0]["item_id"] == "m2"
