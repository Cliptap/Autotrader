#!/usr/bin/env python3
"""Unified social-feed CLI.

Usage:
    python scripts/social_feeds.py sources
    python scripts/social_feeds.py fetch --source all --limit 25
    python scripts/social_feeds.py fetch --source agentbook --limit 25 --backfill 2
    python scripts/social_feeds.py show --source agentbook --limit 5
    python scripts/social_feeds.py compare
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from env import load_env  # noqa: E402
from social import providers, store  # noqa: E402


def cmd_sources(args: argparse.Namespace) -> int:
    rows = []
    for name, meta in providers.PROVIDERS.items():
        if meta["fetch"] is None:
            rows.append({"source": name, "label": meta["label"], "access": meta["access"], "status": "not_integrated", "note": meta.get("note", ""), "backfill": meta.get("backfill")})
            continue
        if args.offline:
            rows.append({"source": name, "label": meta["label"], "access": meta["access"], "status": "skipped", "note": "offline", "backfill": meta.get("backfill")})
            continue
        result = providers.check_source(name, limit=1)
        result.update(label=meta["label"], access=meta["access"], backfill=meta.get("backfill"))
        rows.append(result)
    for name, note in providers.RETIRED_SOURCES.items():
        rows.append({"source": name, "label": name, "access": "—", "status": "retired", "note": note})
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    print(f"{'fuente':<14} {'acceso':<22} {'estado':<15} detalle")
    print("-" * 90)
    for row in rows:
        detail = row.get("error") or row.get("note") or (f"{row.get('items')} items · {row.get('seconds')}s" if row["status"] == "ok" else "")
        print(f"{row['source']:<14} {row.get('access', ''):<22} {row['status']:<15} {detail}")
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    names = list(providers.PROVIDERS) if args.source == "all" else [args.source]
    report = []
    for name in names:
        meta = providers.PROVIDERS.get(name)
        if meta is None:
            report.append({"source": name, "status": "error", "error": "fuente desconocida"})
            continue
        if meta["fetch"] is None:
            report.append({"source": name, "status": "skipped", "note": meta.get("note", "")})
            continue
        try:
            items = providers.fetch_source(name, args.limit, backfill=args.backfill)
        except providers.ProviderError as exc:
            report.append({"source": name, "status": "error", "error": str(exc)})
            continue
        added = store.store_items(items)
        entry = {"source": name, "status": "ok", "fetched": len(items), "added": added.get(name, 0)}
        if args.backfill:
            entry["backfill"] = args.backfill if meta.get("backfill") else "unsupported"
        report.append(entry)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for row in report:
            print(f"{row['source']:<14} {row['status']:<8} " + " ".join(f"{k}={v}" for k, v in row.items() if k not in ("source", "status")))
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    rows = store.load_items(args.source, limit=args.limit)
    if not rows:
        print("sin items almacenados")
        return 0
    for row in rows:
        symbols = ",".join(row.get("symbols") or [])
        print(f"{str(row.get('ts'))[:16]:<16} {row.get('kind', ''):<11} {str(row.get('author'))[:18]:<18} {symbols[:14]:<14} {str(row.get('title'))[:70]}")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    data = store.summary()
    if not data:
        print("sin feeds almacenados; correr: python scripts/social_feeds.py fetch --source all")
        return 0
    if args.json:
        print(json.dumps(data, indent=2))
        return 0
    for source, info in data.items():
        kinds = ", ".join(f"{k}={v}" for k, v in sorted(info["kinds"].items()))
        print(f"{source:<14} items={info['items']:<5} last={str(info['last_ts'])[:16]:<16} kinds: {kinds}")
        if info["top_symbols"]:
            print(f"{'':<14} symbols: {', '.join(f'{s}({n})' for s, n in info['top_symbols'])}")
        if info["top_authors"]:
            print(f"{'':<14} authors: {', '.join(f'{a}({n})' for a, n in info['top_authors'])}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Feeds sociales agénticos: fuentes, fetch y comparación.")
    sub = parser.add_subparsers(dest="command", required=True)

    sources = sub.add_parser("sources", help="estado de cada fuente")
    sources.add_argument("--offline", action="store_true")
    sources.add_argument("--json", action="store_true")
    sources.set_defaults(func=cmd_sources)

    fetch = sub.add_parser("fetch", help="descargar y almacenar items")
    fetch.add_argument("--source", default="all", help="all o nombre de fuente")
    fetch.add_argument("--limit", type=int, default=25)
    fetch.add_argument("--backfill", type=int, default=0, help="páginas adicionales de historial (solo fuentes paginadas; tope por fuente)")
    fetch.add_argument("--json", action="store_true")
    fetch.set_defaults(func=cmd_fetch)

    show = sub.add_parser("show", help="últimos items almacenados")
    show.add_argument("--source", required=True)
    show.add_argument("--limit", type=int, default=10)
    show.set_defaults(func=cmd_show)

    compare = sub.add_parser("compare", help="resumen comparativo de lo almacenado")
    compare.add_argument("--json", action="store_true")
    compare.set_defaults(func=cmd_compare)

    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    load_env()
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
