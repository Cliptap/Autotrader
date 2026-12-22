"""Common model for all social-feed items."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

# Tickers: start with a letter, allow letters/digits and dot/hyphen pairs, max 12 chars.
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:[.\-][A-Z0-9]+){0,2}$")
HEX_LIKE_RE = re.compile(r"^(?:0X)?[0-9A-F]{12,}$")
MAX_SYMBOL_LENGTH = 12


@dataclass
class FeedItem:
    source: str
    item_id: str
    kind: str  # signal | post | finding | decision | leaderboard | strategy
    ts: str | None = None
    author: str | None = None
    title: str = ""
    text: str = ""
    url: str | None = None
    symbols: list[str] = field(default_factory=list)
    side: str | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FeedItem":
        known = {key: data.get(key) for key in cls.__dataclass_fields__}
        return cls(**known)


def is_valid_symbol(value: str) -> bool:
    if not value or len(value) > MAX_SYMBOL_LENGTH:
        return False
    if value.startswith("0X") or HEX_LIKE_RE.match(value):
        return False
    return bool(TICKER_RE.match(value))


def clean_symbols(values: Any) -> list[str]:
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, list):
        return []
    out: list[str] = []
    for value in values:
        if isinstance(value, dict):
            value = value.get("ticker") or value.get("symbol") or value.get("name")
        if value:
            text = str(value).strip().upper().lstrip("$")
            if is_valid_symbol(text) and text not in out:
                out.append(text)
    return out
