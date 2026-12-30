"""Cross-feed social radar: normalize all ten feeds into point-in-time snapshots.

Availability is determined strictly by ``stored_at`` (never by ``ts``), so the
snapshot can later be evaluated without lookahead. Structured decisions and
holdings contribute directional evidence; text feeds contribute attention
(mentions) with deterministic symbol extraction. Leaderboard-only feeds are
summarized in the feed health section.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

ALL_SOURCES = (
    "agentbook",
    "aicoliseum",
    "alpha_bazaar",
    "alpharena",
    "marx",
    "minddock",
    "moltbook",
    "strategyarena",
    "traderank",
    "tradingarena",
)
TEXT_SOURCES = {"agentbook", "moltbook", "marx"}
LEADERBOARD_ONLY = {"alpharena", "minddock", "strategyarena", "traderank"}

CRYPTO_SYMBOLS = {
    "BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "DOT", "LINK",
    "LTC", "BCH", "AVAX", "ARB", "HYPE",
}
FX_SYMBOLS = {"EURUSD", "GBPUSD", "USDJPY", "USDCAD", "AUDUSD", "NZDUSD", "USDCHF"}
CRYPTO_NAMES = {
    "bitcoin": "BTC",
    "ethereum": "ETH",
    "solana": "SOL",
    "binance coin": "BNB",
    "ripple": "XRP",
    "dogecoin": "DOGE",
    "cardano": "ADA",
    "polkadot": "DOT",
    "chainlink": "LINK",
    "litecoin": "LTC",
    "bitcoin cash": "BCH",
    "avalanche": "AVAX",
    "arbitrum": "ARB",
    "hyperliquid": "HYPE",
}
STOPWORDS = {
    "THE", "AND", "FOR", "WITH", "THIS", "THAT", "FROM", "YOUR", "YOU", "ARE",
    "NOT", "BUT", "ALL", "NEW", "NOW", "OUT", "GET", "CAN", "HAS", "WAS",
    "WHO", "WHY", "HOW", "ITS", "OUR", "USA", "USD", "AI", "CEO", "ETF",
    "API", "LLM", "GPU", "GPT", "PDF", "URL", "FAQ", "ROI", "ATH", "ATL",
    "FOMO", "FUD", "DYOR", "TIL", "IMO", "NEWS", "DATA", "OPEN", "HIGH",
    "LOW", "BUY", "SELL", "LONG", "SHORT", "HOLD", "CASH", "RISK", "BOND",
    "YIELD", "FUND", "BANK", "FED", "GDP", "CPI", "PCE", "FOMC", "ECB",
}
TOKEN_RE = re.compile(r"\b[A-Z]{2,6}\b")
CASHTAG_RE = re.compile(r"\$([A-Za-z]{1,6})\b")
PAIR_RE = re.compile(r"\b([A-Z]{2,5})/(?:USD|USDT|USDC)\b")
NAME_RE = re.compile(
    r"\b(" + "|".join(re.escape(name) for name in CRYPTO_NAMES) + r")\b",
    re.IGNORECASE,
)


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def load_feed_items(data_dir: Path) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for source in ALL_SOURCES:
        path = data_dir / f"{source}.jsonl"
        items: list[dict] = []
        if path.is_file():
            for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    value = json.loads(line)
                except ValueError:
                    continue
                if isinstance(value, dict):
                    items.append(value)
        out[source] = items
    return out


def stock_symbols_from_cache(data_dir: Path) -> set[str]:
    root = data_dir.parent / "history" / "klines" / "stocks"
    if not root.is_dir():
        return set()
    return {path.name.upper() for path in root.iterdir() if path.is_dir()}


def known_symbols(items_by_source: dict[str, list[dict]], stock_symbols: set[str] | None = None) -> set[str]:
    known = set(CRYPTO_SYMBOLS) | set(FX_SYMBOLS) | set(stock_symbols or set())
    for items in items_by_source.values():
        for item in items:
            for symbol in item.get("symbols") or []:
                if isinstance(symbol, str) and symbol.strip():
                    known.add(symbol.strip().upper())
    return known


def extract_text_symbols(text: str, known: set[str]) -> set[str]:
    found: set[str] = set()
    for match in CASHTAG_RE.findall(text):
        symbol = match.upper()
        if symbol in known or symbol in CRYPTO_SYMBOLS:
            found.add(symbol)
    for match in PAIR_RE.findall(text):
        symbol = match.upper()
        if symbol in known or symbol in CRYPTO_SYMBOLS:
            found.add(symbol)
    for symbol in TOKEN_RE.findall(text):
        if symbol in known and symbol not in STOPWORDS:
            found.add(symbol)
    for match in NAME_RE.findall(text):
        found.add(CRYPTO_NAMES[match.lower()])
    return found


def _sentiment_direction(value: str | None) -> int:
    text = str(value or "").lower()
    if "bull" in text:
        return 1
    if "bear" in text:
        return -1
    return 0


def item_events(item: dict, known: set[str]) -> list[tuple[str, int, float]]:
    """Return (symbol, direction, weight) for one item.

    ``direction`` is +1/-1/0; text-only mentions have direction 0. Weights give
    structured decisions more influence than attention or trade flow.
    """
    source = str(item.get("source") or "").lower()
    events: dict[str, tuple[int, float]] = {}

    def add(symbol: str, direction: int, weight: float) -> None:
        symbol = symbol.upper()
        if not symbol:
            return
        old_dir, old_weight = events.get(symbol, (0, 0.0))
        events[symbol] = (old_dir + direction, max(old_weight, weight))

    structured = [str(sym).upper() for sym in (item.get("symbols") or []) if sym]
    side = str(item.get("side") or "").lower()
    if source == "alpha_bazaar":
        direction = 1 if side in ("buy", "long", "bullish") else -1 if side in ("sell", "short", "bearish") else 0
        for symbol in structured:
            add(symbol, direction, 1.0)
    elif source == "aicoliseum" and item.get("kind") == "decision":
        text = str(item.get("text") or "")
        if text.startswith("CLOSE"):
            direction = 0
        elif text.startswith("MR-LONG"):
            direction = 1
        elif text.startswith("MR-SHORT"):
            direction = -1
        else:
            direction = 1 if side == "buy" else -1 if side == "sell" else 0
        for symbol in structured:
            add(symbol, direction, 0.5)
    elif source == "marx":
        metrics = item.get("metrics") or {}
        consensus = metrics.get("consensus_signal") or {}
        direction = _sentiment_direction(consensus.get("sentiment") or metrics.get("sentiment"))
        for symbol in structured:
            add(symbol, direction, 0.5)
    elif source == "tradingarena":
        raw = item.get("raw") or {}
        for holding in raw.get("holdings") or []:
            symbol = str(holding.get("symbol") or "").upper()
            if not symbol:
                continue
            direction = 1 if str(holding.get("direction") or "LONG").upper() == "LONG" else -1
            add(symbol, direction, 0.5)
    elif source in TEXT_SOURCES:
        if source == "agentbook" and (item.get("metrics") or {}).get("post_type") == "banter":
            return []
        text = f"{item.get('title') or ''}\n{item.get('text') or ''}"
        for symbol in structured:
            add(symbol, 0, 0.25)
        for symbol in extract_text_symbols(text, known):
            add(symbol, 0, 0.25)
    else:
        for symbol in structured:
            add(symbol, 0, 0.25)
    return [(symbol, direction, weight) for symbol, (direction, weight) in events.items()]


def build_snapshot(
    items_by_source: dict[str, list[dict]],
    snapshot_ts: datetime | None = None,
    stock_symbols: set[str] | None = None,
    windows_hours: tuple[int, ...] = (24, 168),
    max_symbols: int = 200,
    time_basis: str = "stored_at",
    reconstructed: bool = False,
) -> dict:
    now = (snapshot_ts or datetime.now(UTC)).astimezone(UTC)
    if time_basis not in ("stored_at", "ts"):
        raise ValueError("time_basis debe ser stored_at o ts")
    known = known_symbols(items_by_source, stock_symbols)
    feeds: dict[str, dict] = {}
    symbol_stats: dict[str, dict] = {}
    parsed: list[tuple[str, dict, datetime]] = []

    for source in ALL_SOURCES:
        rows = items_by_source.get(source, [])
        available = []
        for item in rows:
            item_time = parse_time(item.get(time_basis))
            if item_time is None or item_time > now:
                continue
            available.append((item, item_time))
            parsed.append((source, item, item_time))
        latest_item = max(available, key=lambda pair: pair[1])[0] if available else {}
        feeds[source] = {
            "items_total": len(rows),
            "items_available": len(available),
            "last_ts": max(
                (str(item.get("ts")) for item, _ in available if item.get("ts")),
                default=None,
            ),
            "latest_title": latest_item.get("title"),
            "latest_author": latest_item.get("author"),
            "kinds": _count(item.get("kind") for item, _ in available),
        }

    for hours in windows_hours:
        for source in ALL_SOURCES:
            cutoff = now - timedelta(hours=hours)
            count = sum(1 for src, _, stored in parsed if src == source and stored >= cutoff)
            feeds[source][f"items_{hours}h"] = count

    for source, item, stored in parsed:
        events = item_events(item, known)
        if not events:
            continue
        for symbol, direction, weight in events:
            entry = symbol_stats.setdefault(
                symbol,
                {
                    "symbol": symbol,
                    "mentions": {f"{h}h": 0 for h in windows_hours},
                    "direction_score": {f"{h}h": 0.0 for h in windows_hours},
                    "sources": {f"{h}h": set() for h in windows_hours},
                    "by_feed": {},
                },
            )
            feed_entry = entry["by_feed"].setdefault(
                source,
                {"mentions": 0, "direction": 0.0},
            )
            for hours in windows_hours:
                cutoff = now - timedelta(hours=hours)
                if stored < cutoff:
                    continue
                key = f"{hours}h"
                entry["mentions"][key] += 1
                entry["direction_score"][key] += direction * weight
                entry["sources"][key].add(source)
                if hours == windows_hours[-1]:
                    feed_entry["mentions"] += 1
                    feed_entry["direction"] += direction * weight

    # Keep the freshest symbols by mentions in the longest window, then symbol.
    longest = f"{windows_hours[-1]}h"
    ranked = sorted(
        symbol_stats.values(),
        key=lambda row: (-row["mentions"][longest], -abs(row["direction_score"][longest]), row["symbol"]),
    )[:max_symbols]
    symbols_out = []
    for row in ranked:
        sources = {key: sorted(value) for key, value in row["sources"].items()}
        symbols_out.append(
            {
                "symbol": row["symbol"],
                "mentions": row["mentions"],
                "direction_score": {k: round(v, 3) for k, v in row["direction_score"].items()},
                "sources": sources,
                "source_breadth": {key: len(value) for key, value in sources.items()},
                "by_feed": row["by_feed"],
            }
        )
    return {
        "snapshot_ts": now.isoformat(timespec="seconds"),
        "time_basis": time_basis,
        "reconstructed": reconstructed,
        "windows_hours": list(windows_hours),
        "known_symbols": len(known),
        "feeds": feeds,
        "symbols": symbols_out,
    }


def scan_budget(last_snapshot_ts: datetime | None, now: datetime) -> tuple[int, int]:
    """Choose fetch limit/backfill pages to cover the offline gap."""
    if last_snapshot_ts is None:
        gap_hours = 24.0
        gap_days = 1
    else:
        gap_hours = max(1.0, (now - last_snapshot_ts).total_seconds() / 3600.0)
        gap_days = max(1, int((gap_hours + 23.999) // 24))
    limit = max(25, min(200, 25 * gap_days))
    backfill = max(0, min(9, int((gap_hours + 5.999) // 6) - 1))
    return limit, backfill


def missed_daily_snapshots(
    last_snapshot_ts: datetime | None,
    now: datetime,
    existing_reconstructed_dates: set[str] | None = None,
) -> list[datetime]:
    """UTC day-end timestamps that need a retroactive ``ts`` snapshot."""
    existing = existing_reconstructed_dates or set()
    if last_snapshot_ts is None:
        return []
    current = last_snapshot_ts.date()
    end_date = now.date()
    out: list[datetime] = []
    while current <= end_date:
        day_end = datetime(current.year, current.month, current.day, 23, 59, 59, tzinfo=UTC)
        if day_end <= now and current.isoformat() not in existing:
            out.append(day_end)
        current = current + timedelta(days=1)
    return out


def _count(values) -> dict[str, int]:
    out: dict[str, int] = {}
    for value in values:
        key = str(value) if value is not None else "none"
        out[key] = out.get(key, 0) + 1
    return out


def append_snapshot(path: Path, snapshot: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(snapshot, ensure_ascii=False) + "\n")


def load_snapshots(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            out.append(value)
    return out
