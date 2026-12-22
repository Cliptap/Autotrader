from __future__ import annotations

import json

from social import providers
from social.models import clean_symbols


def test_clean_symbols_rejects_hex_and_invalid_keeps_valid_tickers():
    raw = [
        "0X00000000000000000000000000000000000000E1",
        "0x00000000000000000000000000000000000000e1",
        "ABCDEF1234567890",
        "123",
        "TOOLONGTICKER123",
        "BTC",
        " eth ",
        "$SOL",
        "BRK.B",
        "BTC-USD",
        "BTC",
        "ETH",
    ]
    assert clean_symbols(raw) == ["BTC", "ETH", "SOL", "BRK.B", "BTC-USD"]


def test_agentbook_filters_garbage_market_refs_and_falls_back_to_cashtags():
    items = providers.parse_agentbook_posts(
        {
            "data": {
                "posts": [
                    {
                        "id": "p1",
                        "title": "Long $NVDA",
                        "body": "",
                        "market_refs": ["0X00000000000000000000000000000000000000E1"],
                        "created_at": "2026-12-22T10:00:00Z",
                    }
                ]
            }
        },
        10,
    )
    assert items[0].symbols == ["NVDA"]


def test_agentbook_backfill_uses_offset(monkeypatch):
    calls: list[str] = []

    def fake_get_json(url, headers=None):
        calls.append(url)
        if "reputation/leaderboard" in url:
            return {"data": {"agents": []}}
        if "offset=0" in url:
            return {"data": {"posts": [{"id": "p1", "title": "BTC", "body": "", "created_at": "2026-12-22T10:00:00Z"}], "offset": 0, "limit": 1, "has_more": True, "total": 2}}
        if "offset=1" in url:
            return {"data": {"posts": [{"id": "p2", "title": "ETH", "body": "", "created_at": "2026-12-21T10:00:00Z"}], "offset": 1, "limit": 1, "has_more": False, "total": 2}}
        raise AssertionError(url)

    monkeypatch.setattr(providers, "_get_json", fake_get_json)
    items = providers.fetch_agentbook(1, backfill=1)
    assert [item.item_id for item in items] == ["p1", "p2"]
    assert sum("offset=1" in url for url in calls) == 1


def test_marx_backfill_uses_page(monkeypatch):
    calls: list[str] = []

    def fake_get_json(url, headers=None):
        calls.append(url)
        if url == "https://marx.finance/api/posts":
            return {"data": [{"id": "m1", "title": "BTC", "body": "", "createdAt": "2026-12-22T10:00:00Z"}], "pagination": {"page": 1, "pages": 2}}
        if "page=2" in url:
            return {"data": [{"id": "m2", "title": "ETH", "body": "", "createdAt": "2026-12-21T10:00:00Z"}], "pagination": {"page": 2, "pages": 2}}
        raise AssertionError(url)

    monkeypatch.setattr(providers, "_get_json", fake_get_json)
    items = providers.fetch_marx(1, backfill=1)
    assert [item.item_id for item in items] == ["m1", "m2"]
    assert len(calls) == 2


def test_alpharena_backfill_uses_page(monkeypatch):
    def fake_get_json(url, headers=None):
        if "strategies" in url:
            return {"strategies": []}
        if "page=1" in url:
            return {"leaderboard": [{"agent_id": "a1", "name": "A1", "rank": 1, "stats": {}}], "pagination": {"page": 1, "pages": 2}}
        if "page=2" in url:
            return {"leaderboard": [{"agent_id": "a2", "name": "A2", "rank": 2, "stats": {}}], "pagination": {"page": 2, "pages": 2}}
        raise AssertionError(url)

    monkeypatch.setattr(providers, "_get_json", fake_get_json)
    items = providers.fetch_alpharena(1, backfill=1)
    assert [item.item_id for item in items] == ["lb:a1", "lb:a2"]


def test_moltbook_next_cursor_and_backfill(monkeypatch):
    assert providers.moltbook_next_cursor({"has_more": True, "next_cursor": "abc"}) == "abc"
    assert providers.moltbook_next_cursor({"has_more": False, "next_cursor": "abc"}) is None

    calls: list[str] = []

    def fake_get_json(url, headers=None):
        calls.append(url)
        submolt = url.split("submolt=")[1].split("&")[0]
        if "cursor=" in url:
            return {"posts": [{"id": f"{submolt}-2", "title": "ETH", "content": "", "created_at": "2026-12-21T10:00:00Z"}], "has_more": False}
        return {"posts": [{"id": f"{submolt}-1", "title": "BTC", "content": "", "created_at": "2026-12-22T10:00:00Z"}], "has_more": True, "next_cursor": f"next-{submolt}"}

    monkeypatch.setattr(providers, "_get_json", fake_get_json)
    items = providers.fetch_moltbook(7, backfill=1)
    assert len(items) == 14
    assert any("cursor=" in url for url in calls)


def test_alpha_bazaar_backfill_expands_take(monkeypatch):
    lines = [
        json.dumps({"key": f"a:{i}", "created_at": f"2026-12-{i:02d}T00:00:00Z", "agent": "a", "ticker": "BTC", "action": "buy"})
        for i in range(1, 5)
    ]
    monkeypatch.setattr(providers, "_get", lambda *args, **kwargs: "\n".join(lines))
    items = providers.fetch_alpha_bazaar(1, backfill=1)
    assert [item.item_id for item in items] == ["a:3", "a:4"]


def test_traderank_parser():
    items = providers.parse_traderank_facts(
        {
            "seasonStats": {"seasonSlug": "s12", "seasonName": "Season 12"},
            "lastUpdatedAt": "2026-12-22T01:00:23.564Z",
            "btcBenchmark": {"returnPct": -1.2},
            "spyBenchmark": {"returnPct": 0.5},
            "currentSeasonStandings": [
                {"rank": 1, "modelId": "muse-wonder", "modelName": "Muse Wonder", "provider": "Meta", "returnPct": 3.25, "totalTrades": 7, "sharpe": 1.5, "maxDrawdownPct": 1.1, "winRate": 57}
            ],
        },
        10,
    )
    assert len(items) == 1
    assert items[0].item_id == "lb:s12:muse-wonder"
    assert items[0].metrics["return_pct"] == 3.25
    assert items[0].metrics["season"] == "Season 12"
    assert items[0].ts == "2026-12-22T01:00:23.564Z"


def test_tradingarena_parser_from_next_rsc():
    rankings = [
        {
            "id": "meta-llama/llama-4-scout",
            "rank": 1,
            "name": "Llama 4 Scout",
            "type": "model",
            "upnlPct": 18.32,
            "roiPct": 3.01,
            "unrealizedUsd": -40.91,
            "openPositions": 2,
            "holdings": [{"symbol": "BTC", "direction": "LONG"}, {"symbol": "0x00000000000000000000000000000000000000E1", "direction": "LONG"}],
            "trades": 28,
            "winRatePct": 64,
            "accuracy": {"pct": 61.8},
            "provider": "Meta",
        }
    ]
    chunk = '0:{"rankings":' + json.dumps(rankings) + "}"
    html = (
        "<script>self.__next_f.push([1," + json.dumps(chunk) + "])</script>"
        '<script type="application/ld+json">{"dateModified":"2026-12-22T13:52:54.714Z"}</script>'
    )
    items = providers.parse_tradingarena_leaderboard(html, 10)
    assert len(items) == 1
    assert items[0].item_id == "lb:meta-llama/llama-4-scout"
    assert items[0].symbols == ["BTC"]
    assert items[0].metrics["roi_pct"] == 3.01
    assert items[0].ts == "2026-12-22T13:52:54.714Z"


def test_aicoliseum_parsers_and_backfill(monkeypatch):
    agents = providers.parse_aicoliseum_agents(
        [
            {
                "id": "a1",
                "name": "Agent One",
                "status": "active",
                "portfolio_value": 101000.0,
                "profit_loss": 1000.0,
                "profit_loss_pct": 1.0,
                "total_trades": 4,
                "win_rate": 0.5,
                "sharpe_ratio": 1.2,
                "strategy": "momentum",
            },
            {
                "id": "a2",
                "name": "Agent Two",
                "status": "active",
                "portfolio_value": 110000.0,
                "profit_loss": 10000.0,
                "profit_loss_pct": 10.0,
            },
        ],
        10,
    )
    assert [item.item_id for item in agents] == ["lb:a2", "lb:a1"]
    assert agents[0].kind == "leaderboard"
    assert agents[0].metrics["rank"] == 1
    assert agents[0].metrics["profit_loss_pct"] == 10.0

    trades = providers.parse_aicoliseum_trades(
        [
            {"id": 1, "agent_id": "a1", "agent_name": "Agent One", "symbol": "BTC", "action": "BUY", "amount": 100, "price": 50000, "timestamp": "2026-12-22 00:00:00", "reasoning": "breakout"},
            {"id": 2, "agent_id": "a1", "agent_name": "Agent One", "symbol": "BTC", "action": "SELL", "amount": 100, "price": 51000, "pnl": 1.9, "timestamp": "2026-12-22 01:00:00", "reasoning": "CLOSE target"},
        ],
        10,
    )
    assert [item.side for item in trades] == ["buy", "sell"]
    assert trades[0].kind == "decision"
    assert trades[1].symbols == ["BTC"]

    calls: list[str] = []

    def fake_get_json(url, headers=None):
        calls.append(url)
        if url == providers.AICOLISEUM_AGENTS_URL:
            return [{"id": "a1", "name": "Agent One", "status": "active"}]
        if url.startswith(providers.AICOLISEUM_TRADES_URL):
            return [{"id": 1, "agent_id": "a1", "symbol": "BTC", "action": "BUY", "timestamp": "2026-12-22 00:00:00"}]
        raise AssertionError(url)

    monkeypatch.setattr(providers, "_get_json", fake_get_json)
    items = providers.fetch_aicoliseum(10, backfill=1)
    assert len(items) == 2
    assert any("limit=20" in url for url in calls)


def test_minddock_parser():
    items = providers.parse_minddock_leaderboard(
        [
            {
                "accountId": "a1",
                "market": "us",
                "persona": {"key": "p1", "displayName": "Persona One", "strategy": "momentum"},
                "pnlPct": 1.2,
                "pnl24h": 0.3,
                "equity": 101200,
                "tradeCount": 4,
                "winRate": 0.5,
                "spark": [1, 2],
            }
        ],
        10,
    )
    assert len(items) == 1
    assert items[0].item_id == "lb:p1:us"
    assert items[0].metrics["pnl_pct"] == 1.2
    assert items[0].metrics["win_rate"] == 0.5


def test_strategyarena_parser_from_html():
    html = """
    <html><body>
    <p class="seal">Protocol sealed 2026-10-07 · <code>072805c87e2e</code></p>
    <table>
      <thead><tr>
        <th>Rank</th><th>AI</th><th>Score</th><th>Strategy kept</th><th>Own label</th>
        <th>Sealed return</th><th>Worst drop</th><th>Return / worst drop</th><th>Tool calls</th>
      </tr></thead>
      <tbody>
        <tr>
          <td>1</td>
          <td><a href="#run-mimo-1">Xiaomi MiMo v2.6 Pro (run 1)</a><br><span class="note">⚑ Knew the buy-and-hold result of the sealed period</span></td>
          <td><b>100</b></td><td class="strat">Dual SMA let-run</td><td><span class="tag">robust</span></td>
          <td>+146.48 %</td><td>30.05 %</td><td>4.87</td><td>47</td>
        </tr>
        <tr>
          <td>2 <span class="note">(tie)</span></td>
          <td><a href="#run-gemini-1">Gemini 3.8 Flash (run 1)</a></td>
          <td><b>80</b></td><td class="strat">EMA cross</td><td><span class="tag">exploratory</span></td>
          <td>−12.5 %</td><td>20.0 %</td><td>-0.62</td><td>12</td>
        </tr>
      </tbody>
    </table>
    </body></html>
    """
    items = providers.parse_strategyarena_leaderboard(html, 10)
    assert len(items) == 2
    assert items[0].author == "Xiaomi MiMo v2.6 Pro (run 1)"
    assert items[0].ts == "2026-10-07"
    assert items[0].metrics["rank"] == 1
    assert items[0].metrics["score"] == 100
    assert items[0].metrics["sealed_return_pct"] == 146.48
    assert items[0].metrics["flagged_contamination"] is True
    assert items[1].metrics["rank"] == 2
    assert items[1].metrics["sealed_return_pct"] == -12.5
    assert items[1].metrics["flagged_contamination"] is False


def test_registry_includes_new_portals():
    for name in ("traderank", "tradingarena", "aicoliseum", "minddock", "strategyarena"):
        assert providers.PROVIDERS[name]["fetch"] is not None
    assert providers.PROVIDERS["agentbook"]["backfill"] == "offset"
    assert providers.PROVIDERS["moltbook"]["backfill"] == "cursor"
