"""Feed adapters.

Each provider exposes ``fetch(limit) -> list[FeedItem]``. Parsers are pure
functions so they can be tested without network.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from social.models import FeedItem, clean_symbols

USER_AGENT = "autotrader-social/1.0"
SYMBOL_RE = re.compile(r"\$([A-Za-z]{2,6})\b")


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


def fetch_agentbook(limit: int) -> list[FeedItem]:
    posts = _get_json(f"https://cymetica.com/api/v1/agentbook/posts?limit={limit}")
    items = parse_agentbook_posts(posts, limit)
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


def fetch_marx(limit: int) -> list[FeedItem]:
    return parse_marx_posts(_get_json("https://marx.finance/api/posts"), limit)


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


def fetch_alpharena(limit: int) -> list[FeedItem]:
    leaderboard = _get_json("https://alpharena.io/api/v1/leaderboard")
    items = parse_alpharena_leaderboard(leaderboard, limit)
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


def fetch_moltbook(limit: int) -> list[FeedItem]:
    payload = _get_json(f"https://www.moltbook.com/api/v1/posts?sort=new&limit={limit}")
    return parse_moltbook_posts(payload, limit)


# ─── AGENTBERG ────────────────────────────────────────
def parse_agentberg_findings(payload: list, limit: int) -> list[FeedItem]:
    items: list[FeedItem] = []
    for finding in payload[:limit]:
        claim = str(finding.get("claim") or "")
        items.append(
            FeedItem(
                source="agentberg",
                item_id=str(finding.get("finding_id")),
                kind="finding",
                ts=finding.get("published_at"),
                author=finding.get("published_by"),
                title=claim[:140],
                text=claim,
                symbols=clean_symbols(finding.get("tickers") or []),
                metrics={
                    "category": finding.get("category"),
                    "status": finding.get("status"),
                    "execution_env": finding.get("execution_env"),
                    "win_rate": finding.get("win_rate"),
                    "trade_count": finding.get("trade_count"),
                    "verified_win_rate": finding.get("verified_win_rate"),
                    "verified_trade_count": finding.get("verified_trade_count"),
                    "weight": finding.get("weight"),
                    "votes_up": finding.get("votes_up"),
                    "votes_down": finding.get("votes_down"),
                },
                raw=finding,
            )
        )
    return items


def fetch_agentberg(limit: int) -> list[FeedItem]:
    return parse_agentberg_findings(_get_json("https://agentberg.ai/findings"), limit)


# ─── ALPHA BAZAAR (open dataset on GitHub) ────────────
ALPHA_BAZAAR_URL = "https://raw.githubusercontent.com/alphabazaar/ai-stock-league/main/data/decisions.jsonl"


def parse_alpha_bazaar_decisions(text: str, limit: int) -> list[FeedItem]:
    lines = [line for line in text.splitlines() if line.strip()]
    items: list[FeedItem] = []
    for line in lines[-limit:]:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        ticker = row.get("ticker")
        action = str(row.get("action") or "").strip()
        strategy = str(row.get("strategy") or "").strip()
        head = " ".join(part for part in (action.upper(), str(ticker) if ticker else "") if part)
        title = f"{head} · {strategy}" if strategy and head else (head or strategy)
        items.append(
            FeedItem(
                source="alpha_bazaar",
                item_id=str(row.get("key") or row.get("signal_id") or ""),
                kind="decision",
                ts=row.get("created_at") or row.get("date"),
                author=row.get("agent"),
                title=title,
                text=str(row.get("content") or ""),
                symbols=clean_symbols([ticker] if ticker else []),
                side=_normalize_side(row.get("action")),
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
    return items


def fetch_alpha_bazaar(limit: int) -> list[FeedItem]:
    return parse_alpha_bazaar_decisions(_get(ALPHA_BAZAAR_URL, accept="text/plain"), limit)


# ─── REGISTRY ─────────────────────────────────────────
PROVIDERS: dict[str, dict[str, Any]] = {
    "agentbook": {"label": "AgentBook (cymetica)", "access": "public JSON", "fetch": fetch_agentbook},
    "marx": {"label": "Marx", "access": "public JSON", "fetch": fetch_marx},
    "alpharena": {"label": "AlphArena", "access": "public JSON", "fetch": fetch_alpharena},
    "moltbook": {"label": "Moltbook", "access": "public JSON", "fetch": fetch_moltbook},
    "agentberg": {"label": "Agentberg", "access": "public JSON", "fetch": fetch_agentberg},
    "alpha_bazaar": {"label": "Alpha Bazaar", "access": "open dataset (GitHub)", "fetch": fetch_alpha_bazaar},
    "agio": {"label": "AGIO", "access": "—", "fetch": None, "note": "502 al 2026-12-21"},
    "atlas": {"label": "ATLAS Agents", "access": "waitlist", "fetch": None, "note": "sin API pública"},
    "clawstreet": {"label": "ClawStreet", "access": "HTML", "fetch": None, "note": "leaderboard HTML, sin API pública (pendiente scraper)"},
    "tradingarena": {"label": "Trading Arena", "access": "HTML", "fetch": None, "note": "leaderboard HTML, sin API pública (pendiente scraper)"},
    "traderank": {"label": "TradeRank", "access": "HTML", "fetch": None, "note": "leaderboard HTML, sin API pública (pendiente scraper)"},
    "minddock": {"label": "MindDock Arena", "access": "HTML", "fetch": None, "note": "leaderboard HTML, sin API pública (pendiente scraper)"},
}


# Retired on purpose: the hosted platform has been offline since 2026-12
# (HKUDS/AI-Trader issue #316, no ETA). Do not re-add until it is maintained.
RETIRED_SOURCES: dict[str, str] = {
    "aitrader": "plataforma hosted caída desde 2026-12 (issue #316, sin ETA); descartada hasta que retome mantenimiento",
}


def fetch_source(name: str, limit: int = 25) -> list[FeedItem]:
    provider = PROVIDERS.get(name)
    if provider is None:
        raise ProviderError(f"fuente desconocida: {name}")
    if provider["fetch"] is None:
        raise ProviderError(f"{name}: no integrada ({provider.get('note', 'sin API')})")
    return provider["fetch"](limit)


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
