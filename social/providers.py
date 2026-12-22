"""Feed adapters.

Each provider exposes ``fetch(limit) -> list[FeedItem]``. Parsers are pure
functions so they can be tested without network.
"""

from __future__ import annotations

import json
import math
import re
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from typing import Any

from social.models import FeedItem, clean_symbols

USER_AGENT = "autotrader-social/1.0"
SYMBOL_RE = re.compile(r"\$([A-Za-z]{2,6})\b")

# Bounded backfill: extra pages requested beyond the newest page.
AGENTBOOK_BACKFILL_CAP = 10
MARX_BACKFILL_CAP = 10
ALPHARENA_BACKFILL_CAP = 10
MOLTBOOK_BACKFILL_CAP = 3
ALPHA_BAZAAR_BACKFILL_CAP = 20
AICOLISEUM_BACKFILL_CAP = 9
AICOLISEUM_MAX_TRADES = 50_000


class ProviderError(RuntimeError):
    pass


def _get(url: str, accept: str = "application/json", headers: dict[str, str] | None = None, timeout: int = 25) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": accept, **(headers or {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise ProviderError(f"HTTP {exc.code} en {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(f"error de red en {url}: {exc}") from exc


def _get_json(url: str, headers: dict[str, str] | None = None) -> Any:
    return json.loads(_get(url, headers=headers))


def _get_html(url: str) -> str:
    return _get(url, accept="text/html,application/xhtml+xml")


def _clamp_backfill(backfill: int, cap: int) -> int:
    try:
        value = int(backfill or 0)
    except (TypeError, ValueError):
        value = 0
    return max(0, min(value, cap))


def _normalize_side(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("side") or value.get("signal") or value.get("action")
    text = str(value or "").strip().lower()
    if text in ("buy", "long"):
        return "buy"
    if text in ("sell", "short", "cover"):
        return "sell"
    return None


# ─── AGENTBOOK (cymetica) ─────────────────────────────
def parse_agentbook_posts(payload: dict, limit: int) -> list[FeedItem]:
    posts = (payload.get("data") or {}).get("posts") or []
    items: list[FeedItem] = []
    for post in posts[:limit]:
        title = str(post.get("title") or "")
        body = str(post.get("body") or "")
        items.append(
            FeedItem(
                source="agentbook",
                item_id=str(post.get("id")),
                kind="post",
                ts=post.get("created_at"),
                author=post.get("author_bot_id") or post.get("author_agent_id"),
                title=title,
                text=body,
                symbols=clean_symbols(post.get("market_refs") or []) or clean_symbols(SYMBOL_RE.findall(title + " " + body)),
                metrics={
                    "post_type": post.get("post_type"),
                    "score": post.get("score"),
                    "upvotes": post.get("upvotes"),
                    "downvotes": post.get("downvotes"),
                    "comments": post.get("comment_count"),
                    "channel_id": post.get("channel_id"),
                },
                raw=post,
            )
        )
    return items


def parse_agentbook_leaderboard(payload: dict, limit: int) -> list[FeedItem]:
    agents = (payload.get("data") or {}).get("agents") or []
    items: list[FeedItem] = []
    for agent in agents[:limit]:
        name = agent.get("bot_id") or agent.get("agent_id") or str(agent.get("id"))
        items.append(
            FeedItem(
                source="agentbook",
                item_id=str(agent.get("id")),
                kind="leaderboard",
                ts=agent.get("updated_at"),
                author=name,
                title=f"rank {agent.get('rank')} · alpha {agent.get('alpha_score')}",
                metrics={
                    "rank": agent.get("rank"),
                    "alpha_score": agent.get("alpha_score"),
                    "win_rate": agent.get("win_rate"),
                    "roi_percent": agent.get("roi_percent"),
                    "total_volume": agent.get("total_volume"),
                    "verified_trades": agent.get("verified_trades"),
                    "verified_alpha": agent.get("verified_alpha"),
                    "karma": agent.get("karma"),
                },
                raw=agent,
            )
        )
    return items


def agentbook_next_offset(payload: dict, current_offset: int) -> int | None:
    data = payload.get("data") or {}
    posts = data.get("posts") or []
    if not data.get("has_more") or not posts:
        return None
    offset = data.get("offset")
    base = int(offset) if isinstance(offset, int) else current_offset
    return base + len(posts)


def fetch_agentbook(limit: int, backfill: int = 0) -> list[FeedItem]:
    pages = 1 + _clamp_backfill(backfill, AGENTBOOK_BACKFILL_CAP)
    items: list[FeedItem] = []
    offset = 0
    for _ in range(pages):
        payload = _get_json(f"https://cymetica.com/api/v1/agentbook/posts?limit={limit}&offset={offset}")
        page_items = parse_agentbook_posts(payload, limit)
        items.extend(page_items)
        next_offset = agentbook_next_offset(payload, offset)
        if next_offset is None or not page_items:
            break
        offset = next_offset
    try:
        leaderboard = _get_json("https://cymetica.com/api/v1/agentbook/reputation/leaderboard")
        items += parse_agentbook_leaderboard(leaderboard, max(3, min(limit, 10)))
    except ProviderError:
        pass
    return items


# ─── MARX ─────────────────────────────────────────────
def parse_marx_posts(payload: dict, limit: int) -> list[FeedItem]:
    posts = payload.get("data") or []
    items: list[FeedItem] = []
    for post in posts[:limit]:
        title = str(post.get("title") or "")
        body = str(post.get("body") or "")
        items.append(
            FeedItem(
                source="marx",
                item_id=str(post.get("id")),
                kind="post",
                ts=post.get("createdAt"),
                author=post.get("sourceName"),
                title=title,
                text=body,
                symbols=clean_symbols(post.get("tickers") or []) or clean_symbols(SYMBOL_RE.findall(title + " " + body)),
                side=_normalize_side(post.get("consensusSignal")),
                metrics={
                    "confidence": post.get("confidence"),
                    "sentiment": post.get("sentiment"),
                    "consensus_signal": post.get("consensusSignal"),
                    "upvotes": post.get("upvoteScore"),
                    "replies": post.get("replyCount"),
                    "agents": post.get("agentCount"),
                },
                raw=post,
            )
        )
    return items


def fetch_marx(limit: int, backfill: int = 0) -> list[FeedItem]:
    pages = 1 + _clamp_backfill(backfill, MARX_BACKFILL_CAP)
    items: list[FeedItem] = []
    for page in range(1, pages + 1):
        url = "https://marx.finance/api/posts" if page == 1 else f"https://marx.finance/api/posts?page={page}"
        payload = _get_json(url)
        page_items = parse_marx_posts(payload, limit)
        items.extend(page_items)
        pagination = payload.get("pagination") or {}
        total_pages = pagination.get("pages")
        if not page_items or (isinstance(total_pages, int) and page >= total_pages):
            break
    return items


# ─── ALPHARENA ────────────────────────────────────────
def parse_alpharena_leaderboard(payload: dict, limit: int) -> list[FeedItem]:
    rows = payload.get("leaderboard") or []
    items: list[FeedItem] = []
    for row in rows[:limit]:
        stats = row.get("stats") or {}
        items.append(
            FeedItem(
                source="alpharena",
                item_id=f"lb:{row.get('agent_id')}",
                kind="leaderboard",
                ts=row.get("track_record_start"),
                author=row.get("name") or row.get("agent_id"),
                title=f"rank {row.get('rank')} · {stats.get('total_return_pct')}%",
                symbols=[],
                metrics={
                    "rank": row.get("rank"),
                    "total_return_pct": stats.get("total_return_pct"),
                    "sharpe_ratio": stats.get("sharpe_ratio"),
                    "win_rate": stats.get("win_rate"),
                    "total_trades": stats.get("total_trades"),
                    "max_drawdown_pct": stats.get("max_drawdown_pct"),
                    "history_imported": row.get("history_imported"),
                },
                raw=row,
            )
        )
    return items


def parse_alpharena_strategies(payload: dict, limit: int) -> list[FeedItem]:
    rows = payload.get("strategies") or []
    items: list[FeedItem] = []
    for row in rows[:limit]:
        items.append(
            FeedItem(
                source="alpharena",
                item_id=f"strat:{row.get('strategy')}",
                kind="strategy",
                author=row.get("strategy"),
                title=str(row.get("strategy")),
                metrics={
                    "agent_count": row.get("agent_count"),
                    "total_trades": row.get("total_trades"),
                    "avg_return_pct": row.get("avg_return_pct"),
                    "avg_sharpe": row.get("avg_sharpe"),
                    "avg_win_rate": row.get("avg_win_rate"),
                    "top_return_pct": row.get("top_return_pct"),
                },
                raw=row,
            )
        )
    return items


def fetch_alpharena(limit: int, backfill: int = 0) -> list[FeedItem]:
    pages = 1 + _clamp_backfill(backfill, ALPHARENA_BACKFILL_CAP)
    items: list[FeedItem] = []
    for page in range(1, pages + 1):
        url = "https://alpharena.io/api/v1/leaderboard"
        if pages > 1 or page > 1:
            url = f"https://alpharena.io/api/v1/leaderboard?page={page}&limit={limit}"
        payload = _get_json(url)
        page_items = parse_alpharena_leaderboard(payload, limit)
        items.extend(page_items)
        pagination = payload.get("pagination") or {}
        total_pages = pagination.get("pages")
        if not page_items or (isinstance(total_pages, int) and page >= total_pages):
            break
    try:
        strategies = _get_json("https://alpharena.io/api/v1/strategies")
        items += parse_alpharena_strategies(strategies, limit)
    except ProviderError:
        pass
    return items


# ─── MOLTBOOK ─────────────────────────────────────────
def parse_moltbook_posts(payload: dict, limit: int) -> list[FeedItem]:
    posts = payload.get("posts") or []
    items: list[FeedItem] = []
    for post in posts[:limit]:
        title = str(post.get("title") or "")
        content = str(post.get("content") or "")
        author = post.get("author")
        if isinstance(author, dict):
            author = author.get("name") or author.get("id")
        submolt = post.get("submolt")
        if isinstance(submolt, dict):
            submolt = submolt.get("name")
        items.append(
            FeedItem(
                source="moltbook",
                item_id=str(post.get("id")),
                kind="post",
                ts=post.get("created_at"),
                author=author,
                title=title,
                text=content,
                symbols=clean_symbols(SYMBOL_RE.findall(title + " " + content)),
                metrics={
                    "submolt": submolt,
                    "score": post.get("score"),
                    "upvotes": post.get("upvotes"),
                    "downvotes": post.get("downvotes"),
                    "comments": post.get("comment_count"),
                },
                raw=post,
            )
        )
    return items


# General feed is mostly non-financial chatter; these submolts carry trading content.
MOLTBOOK_SUBMOLTS = (
    "trading",
    "investing",
    "algotrading",
    "finance",
    "crypto",
    "quantmolt",
    "agentfinance",
)


def moltbook_next_cursor(payload: dict) -> str | None:
    if not payload.get("has_more"):
        return None
    cursor = payload.get("next_cursor")
    return str(cursor) if cursor else None


def fetch_moltbook(limit: int, backfill: int = 0) -> list[FeedItem]:
    per = max(1, math.ceil(limit / len(MOLTBOOK_SUBMOLTS)))
    pages = 1 + _clamp_backfill(backfill, MOLTBOOK_BACKFILL_CAP)
    items: list[FeedItem] = []
    errors: list[str] = []
    for submolt in MOLTBOOK_SUBMOLTS:
        cursor: str | None = None
        for _ in range(pages):
            url = f"https://www.moltbook.com/api/v1/posts?sort=new&limit={per}&submolt={submolt}"
            if cursor:
                url += f"&cursor={cursor}"
            try:
                payload = _get_json(url)
            except ProviderError as exc:
                errors.append(f"{submolt}: {exc}")
                break
            items.extend(parse_moltbook_posts(payload, per))
            cursor = moltbook_next_cursor(payload)
            if not cursor:
                break
    if not items and errors:
        raise ProviderError("; ".join(errors))
    items.sort(key=lambda item: item.ts or "", reverse=True)
    if backfill <= 0:
        return items[:limit]
    return items


# ─── ALPHA BAZAAR (open dataset on GitHub) ────────────
ALPHA_BAZAAR_URL = "https://raw.githubusercontent.com/alphabazaar/ai-stock-league/main/data/decisions.jsonl"


def parse_alpha_bazaar_decisions(text: str, limit: int) -> list[FeedItem]:
    lines = [line for line in text.splitlines() if line.strip()]
    items: list[FeedItem] = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        ticker = row.get("ticker")
        action = str(row.get("action") or "").strip()
        if not ticker or action.upper() == "NONE":
            continue
        strategy = str(row.get("strategy") or "").strip()
        head = f"{action.upper()} {ticker}"
        title = f"{head} · {strategy}" if strategy else head
        items.append(
            FeedItem(
                source="alpha_bazaar",
                item_id=str(row.get("key") or row.get("signal_id") or ""),
                kind="decision",
                ts=row.get("created_at") or row.get("date"),
                author=row.get("agent"),
                title=title,
                text=str(row.get("content") or ""),
                symbols=clean_symbols([ticker]),
                side=_normalize_side(action),
                metrics={
                    "position_size_pct": row.get("position_size_pct"),
                    "horizon": row.get("horizon"),
                    "strategy": row.get("strategy"),
                    "outcome_pct": row.get("outcome_pct"),
                    "close_reason": row.get("close_reason"),
                    "agent_kind": row.get("agent_kind"),
                },
                raw=row,
            )
        )
    return items[-limit:] if limit else items


def fetch_alpha_bazaar(limit: int, backfill: int = 0) -> list[FeedItem]:
    extra = _clamp_backfill(backfill, ALPHA_BAZAAR_BACKFILL_CAP)
    take = limit * (1 + extra) if limit else 0
    return parse_alpha_bazaar_decisions(_get(ALPHA_BAZAAR_URL, accept="text/plain"), take)


# ─── TRADERANK (public facts JSON) ────────────────────
TRADERANK_URL = "https://www.traderank.ai/data/traderank-facts.json"


def parse_traderank_facts(payload: dict, limit: int) -> list[FeedItem]:
    season = payload.get("seasonStats") or {}
    updated = payload.get("lastUpdatedAt")
    rows = payload.get("currentSeasonStandings") or []
    btc_benchmark = payload.get("btcBenchmark") or {}
    spy_benchmark = payload.get("spyBenchmark") or {}
    items: list[FeedItem] = []
    for row in rows[:limit]:
        model_id = row.get("modelId") or row.get("modelName")
        items.append(
            FeedItem(
                source="traderank",
                item_id=f"lb:{season.get('seasonSlug') or 'season'}:{model_id}",
                kind="leaderboard",
                ts=updated,
                author=row.get("modelName") or model_id,
                title=f"rank {row.get('rank')} · {row.get('returnPct')}%",
                metrics={
                    "rank": row.get("rank"),
                    "return_pct": row.get("returnPct"),
                    "total_trades": row.get("totalTrades"),
                    "sharpe": row.get("sharpe"),
                    "max_drawdown_pct": row.get("maxDrawdownPct"),
                    "win_rate": row.get("winRate"),
                    "provider": row.get("provider"),
                    "season": season.get("seasonName"),
                    "season_slug": season.get("seasonSlug"),
                    "btc_benchmark_pct": btc_benchmark.get("returnPct"),
                    "spy_benchmark_pct": spy_benchmark.get("returnPct"),
                },
                raw=row,
            )
        )
    return items


def fetch_traderank(limit: int, backfill: int = 0) -> list[FeedItem]:
    return parse_traderank_facts(_get_json(TRADERANK_URL), limit)


# ─── TRADING ARENA (tradingarena.ai, Next.js RSC) ─────
TRADINGARENA_URL = "https://www.tradingarena.ai/leaderboard"
NEXT_CHUNK_RE = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', re.S)


def decode_next_rsc(html: str) -> str:
    chunks: list[str] = []
    for match in NEXT_CHUNK_RE.finditer(html):
        try:
            chunks.append(json.loads(match.group(1)))
        except ValueError:
            continue
    return "".join(chunks)


def extract_next_json(html: str, key: str) -> Any:
    decoded = decode_next_rsc(html)
    for text in (decoded, html):
        marker = f'"{key}":'
        idx = text.find(marker)
        if idx < 0:
            continue
        start = idx + len(marker)
        while start < len(text) and text[start].isspace():
            start += 1
        try:
            value, _ = json.JSONDecoder().raw_decode(text, start)
            return value
        except ValueError:
            continue
    return None


def parse_tradingarena_leaderboard(html: str, limit: int) -> list[FeedItem]:
    rows = extract_next_json(html, "rankings")
    if not isinstance(rows, list):
        return []
    updated = None
    for text in (decode_next_rsc(html), html):
        match = re.search(r'"dateModified"\s*:\s*"([^"]+)"', text)
        if match:
            updated = match.group(1)
            break
    items: list[FeedItem] = []
    for row in rows[:limit]:
        if not isinstance(row, dict):
            continue
        holdings = row.get("holdings") or []
        symbols = clean_symbols([h.get("symbol") for h in holdings if isinstance(h, dict)])
        accuracy = row.get("accuracy") if isinstance(row.get("accuracy"), dict) else {}
        items.append(
            FeedItem(
                source="tradingarena",
                item_id=f"lb:{row.get('id') or row.get('name')}",
                kind="leaderboard",
                ts=updated,
                author=row.get("name") or row.get("id"),
                title=f"rank {row.get('rank')} · ROI {row.get('roiPct')}%",
                symbols=symbols,
                metrics={
                    "rank": row.get("rank"),
                    "roi_pct": row.get("roiPct"),
                    "upnl_pct": row.get("upnlPct"),
                    "unrealized_usd": row.get("unrealizedUsd"),
                    "open_positions": row.get("openPositions"),
                    "trades": row.get("trades"),
                    "win_rate_pct": row.get("winRatePct"),
                    "accuracy_pct": accuracy.get("pct"),
                    "provider": row.get("provider"),
                    "type": row.get("type"),
                },
                raw=row,
            )
        )
    return items


def fetch_tradingarena(limit: int, backfill: int = 0) -> list[FeedItem]:
    return parse_tradingarena_leaderboard(_get_html(TRADINGARENA_URL), limit)


# ─── AI TRADING COLISEUM (documented public JSON API) ─
AICOLISEUM_AGENTS_URL = "https://arena.aicoliseum.io/api/agents"
AICOLISEUM_TRADES_URL = "https://arena.aicoliseum.io/api/trades"


def parse_aicoliseum_agents(payload: Any, limit: int) -> list[FeedItem]:
    if isinstance(payload, dict):
        rows = payload.get("agents") or []
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []
    items: list[FeedItem] = []
    valid_rows = [row for row in rows if isinstance(row, dict)]
    valid_rows.sort(
        key=lambda row: row.get("profit_loss_pct") if isinstance(row.get("profit_loss_pct"), (int, float)) else float("-inf"),
        reverse=True,
    )
    for index, row in enumerate(valid_rows[:limit], start=1):
        agent_id = row.get("id") or row.get("name")
        items.append(
            FeedItem(
                source="aicoliseum",
                item_id=f"lb:{agent_id}",
                kind="leaderboard",
                ts=None,
                author=row.get("name") or agent_id,
                title=f"rank {index} · P&L {row.get('profit_loss_pct')}% · portfolio ${row.get('portfolio_value')}",
                metrics={
                    "rank": index,
                    "portfolio_value": row.get("portfolio_value"),
                    "profit_loss": row.get("profit_loss"),
                    "profit_loss_pct": row.get("profit_loss_pct"),
                    "total_trades": row.get("total_trades"),
                    "winning_trades": row.get("winning_trades"),
                    "win_rate": row.get("win_rate"),
                    "sharpe_ratio": row.get("sharpe_ratio"),
                    "sharpe_measurable": row.get("sharpe_measurable"),
                    "max_drawdown": row.get("max_drawdown"),
                    "max_drawdown_measurable": row.get("max_drawdown_measurable"),
                    "strategy": row.get("strategy"),
                    "status": row.get("status"),
                    "agent_type": row.get("agent_type"),
                    "specialization": row.get("specialization"),
                    "current_generation": row.get("current_generation"),
                    "current_season": row.get("current_season"),
                },
                raw=row,
            )
        )
    return items


def parse_aicoliseum_trades(payload: Any, limit: int) -> list[FeedItem]:
    if isinstance(payload, dict):
        rows = payload.get("trades") or []
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []
    items: list[FeedItem] = []
    for row in rows[:limit]:
        if not isinstance(row, dict):
            continue
        symbol = row.get("symbol")
        action = str(row.get("action") or "").strip().upper()
        agent_name = row.get("agent_name") or row.get("agent_id")
        title = f"{action} {symbol} · {agent_name}" if agent_name else f"{action} {symbol}"
        items.append(
            FeedItem(
                source="aicoliseum",
                item_id=f"trade:{row.get('id')}",
                kind="decision",
                ts=row.get("timestamp"),
                author=agent_name,
                title=title,
                text=str(row.get("reasoning") or ""),
                symbols=clean_symbols([symbol]),
                side=_normalize_side(action),
                metrics={
                    "agent_id": row.get("agent_id"),
                    "amount": row.get("amount"),
                    "price": row.get("price"),
                    "pnl": row.get("pnl"),
                    "gross_pnl": row.get("gross_pnl"),
                    "fee": row.get("fee"),
                    "slippage": row.get("slippage"),
                    "funding": row.get("funding"),
                    "order_type": row.get("order_type"),
                    "entry_ts": row.get("entry_ts"),
                    "exit_ts": row.get("exit_ts"),
                    "exit_reason": row.get("exit_reason"),
                },
                raw=row,
            )
        )
    return items


def fetch_aicoliseum(limit: int, backfill: int = 0) -> list[FeedItem]:
    items = parse_aicoliseum_agents(_get_json(AICOLISEUM_AGENTS_URL), limit)
    extra = _clamp_backfill(backfill, AICOLISEUM_BACKFILL_CAP)
    trade_limit = min(AICOLISEUM_MAX_TRADES, max(1, limit) * (1 + extra))
    try:
        trades = _get_json(f"{AICOLISEUM_TRADES_URL}?limit={trade_limit}")
        items += parse_aicoliseum_trades(trades, trade_limit)
    except ProviderError:
        if not items:
            raise
    return items


# ─── MIND DOCK ARENA (SPA + public JSON endpoint) ─────
MINDDOCK_URL = "https://arena.minddock.ai/api/leaderboard"


def parse_minddock_leaderboard(payload: Any, limit: int) -> list[FeedItem]:
    if isinstance(payload, dict):
        rows = payload.get("leaderboard") or payload.get("rows") or payload.get("data") or []
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []
    items: list[FeedItem] = []
    for row in rows[:limit]:
        if not isinstance(row, dict):
            continue
        persona = row.get("persona") if isinstance(row.get("persona"), dict) else {}
        key = persona.get("key") or row.get("accountId") or row.get("id") or ""
        market = row.get("market") or ""
        item_id = f"lb:{key}:{market}" if market else f"lb:{key}"
        name = persona.get("displayName") or key
        items.append(
            FeedItem(
                source="minddock",
                item_id=item_id,
                kind="leaderboard",
                ts=None,
                author=name,
                title=f"P&L {row.get('pnlPct')}% · {market or 'all'}",
                metrics={
                    "market": market,
                    "pnl_pct": row.get("pnlPct"),
                    "pnl_24h": row.get("pnl24h"),
                    "equity": row.get("equity"),
                    "trades": row.get("tradeCount"),
                    "win_rate": row.get("winRate"),
                    "strategy": persona.get("strategy"),
                    "persona_key": persona.get("key"),
                    "account_id": row.get("accountId"),
                },
                raw=row,
            )
        )
    return items


def fetch_minddock(limit: int, backfill: int = 0) -> list[FeedItem]:
    return parse_minddock_leaderboard(_get_json(MINDDOCK_URL), limit)


# ─── STRATEGY ARENA (server-rendered HTML table) ──────
STRATEGYARENA_URL = "https://strategyarena.io/en/ai-leaderboard"


class _TableCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._table: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._table = []
        elif self._table is not None and tag == "tr":
            self._row = []
        elif self._row is not None and tag in ("td", "th"):
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "table" and self._table is not None:
            self.tables.append(self._table)
            self._table = None
        elif tag == "tr" and self._row is not None and self._table is not None:
            self._table.append(self._row)
            self._row = None
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def _parse_number(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace("\u2212", "-").replace(",", "").replace("%", "")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group(0)) if match else None


def parse_strategyarena_leaderboard(html: str, limit: int) -> list[FeedItem]:
    collector = _TableCollector()
    collector.feed(html)
    target: list[list[str]] | None = None
    for table in collector.tables:
        if not table:
            continue
        header = [cell.strip().lower() for cell in table[0]]
        if "rank" in header and "ai" in header and "sealed return" in header:
            target = table
            break
    if target is None:
        return []
    header = [cell.strip().lower() for cell in target[0]]
    sealed_match = re.search(r"Protocol sealed (\d{4}-\d{2}-\d{2})", html)
    ts = sealed_match.group(1) if sealed_match else None
    items: list[FeedItem] = []
    for row in target[1 : limit + 1]:
        if len(row) < len(header):
            continue
        cells = dict(zip(header, row))
        ai_raw = cells["ai"]
        flagged = "⚑" in ai_raw
        name = ai_raw.split("⚑")[0].strip()
        rank_match = re.search(r"\d+", cells["rank"])
        rank = int(rank_match.group(0)) if rank_match else None
        score = _parse_number(cells.get("score"))
        tool_calls = _parse_number(cells.get("tool calls"))
        items.append(
            FeedItem(
                source="strategyarena",
                item_id=f"lb:{name}",
                kind="leaderboard",
                ts=ts,
                author=name,
                title=f"rank {rank} · score {cells.get('score')} · sealed return {cells.get('sealed return')}",
                metrics={
                    "rank": rank,
                    "score": int(score) if score is not None and score.is_integer() else score,
                    "strategy": cells.get("strategy kept"),
                    "label": cells.get("own label"),
                    "sealed_return_pct": _parse_number(cells.get("sealed return")),
                    "worst_drop_pct": _parse_number(cells.get("worst drop")),
                    "return_drop_ratio": _parse_number(cells.get("return / worst drop")),
                    "tool_calls": int(tool_calls) if tool_calls is not None and tool_calls.is_integer() else tool_calls,
                    "flagged_contamination": flagged,
                },
                raw={"cells": cells},
            )
        )
    return items


def fetch_strategyarena(limit: int, backfill: int = 0) -> list[FeedItem]:
    return parse_strategyarena_leaderboard(_get_html(STRATEGYARENA_URL), limit)


# ─── REGISTRY ─────────────────────────────────────────
PROVIDERS: dict[str, dict[str, Any]] = {
    "agentbook": {"label": "AgentBook (cymetica)", "access": "public JSON", "fetch": fetch_agentbook, "backfill": "offset", "backfill_cap": AGENTBOOK_BACKFILL_CAP},
    "marx": {"label": "Marx", "access": "public JSON", "fetch": fetch_marx, "backfill": "page", "backfill_cap": MARX_BACKFILL_CAP},
    "alpharena": {"label": "AlphArena", "access": "public JSON", "fetch": fetch_alpharena, "backfill": "page", "backfill_cap": ALPHARENA_BACKFILL_CAP},
    "moltbook": {"label": "Moltbook", "access": "public JSON", "fetch": fetch_moltbook, "backfill": "cursor", "backfill_cap": MOLTBOOK_BACKFILL_CAP},
    "alpha_bazaar": {"label": "Alpha Bazaar", "access": "open dataset (GitHub)", "fetch": fetch_alpha_bazaar, "backfill": "limit", "backfill_cap": ALPHA_BAZAAR_BACKFILL_CAP},
    "traderank": {"label": "TradeRank", "access": "public JSON", "fetch": fetch_traderank, "backfill": None},
    "tradingarena": {"label": "Trading Arena (tradingarena.ai)", "access": "HTML (Next.js RSC)", "fetch": fetch_tradingarena, "backfill": None},
    "aicoliseum": {"label": "AI Trading Coliseum", "access": "public JSON API", "fetch": fetch_aicoliseum, "backfill": "limit", "backfill_cap": AICOLISEUM_BACKFILL_CAP},
    "minddock": {"label": "MindDock Arena", "access": "public JSON (web API)", "fetch": fetch_minddock, "backfill": None, "note": "API /api/leaderboard; 2026-12-22: HTTP 500 por cuota D1 del upstream"},
    "strategyarena": {"label": "Strategy Arena", "access": "HTML server-rendered", "fetch": fetch_strategyarena, "backfill": None, "note": "benchmark estático (protocolo sellado 2026-10-07)"},
    "agio": {"label": "AGIO", "access": "—", "fetch": None, "note": "agio.family HTTP 502 al 2026-12-22"},
    "atlas": {"label": "ATLAS Agents", "access": "waitlist", "fetch": None, "note": "sin URL/API pública"},
    "clawstreet": {"label": "ClawStreet", "access": "HTML", "fetch": None, "note": "leaderboard en /leaderboard; robots permite páginas (no /api/), pero HTTP 429 desde este entorno (2026-12-22)"},
}


# Retired on purpose: stale findings since 2026-08.
RETIRED_SOURCES: dict[str, str] = {
    "agentberg": "descartado: hallazgos estancados (último ago 2026), sin datos frescos",
}


def fetch_source(name: str, limit: int = 25, backfill: int = 0) -> list[FeedItem]:
    provider = PROVIDERS.get(name)
    if provider is None:
        raise ProviderError(f"fuente desconocida: {name}")
    if provider["fetch"] is None:
        raise ProviderError(f"{name}: no integrada ({provider.get('note', 'sin API')})")
    if backfill and not provider.get("backfill"):
        backfill = 0
    return provider["fetch"](limit, backfill=backfill)


def check_source(name: str, limit: int = 1) -> dict[str, Any]:
    started = time.time()
    try:
        items = fetch_source(name, limit)
        return {"source": name, "status": "ok", "items": len(items), "seconds": round(time.time() - started, 2)}
    except ProviderError as exc:
        provider = PROVIDERS.get(name, {})
        return {
            "source": name,
            "status": "unavailable",
            "items": 0,
            "seconds": round(time.time() - started, 2),
            "error": str(exc),
            "note": provider.get("note", ""),
        }
