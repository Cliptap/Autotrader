"""Common model for all social-feed items."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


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
            text = str(value).strip().upper()
            if text and text not in out:
                out.append(text)
    return out
