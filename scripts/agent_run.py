#!/usr/bin/env python3
"""Run an OpenCode command headless and log the output.

Designed for cron: one agent process per run, output saved to
state/agent_runs/, never interactive.

Usage:
    python scripts/agent_run.py --command daily-review
    python scripts/agent_run.py --command research-hypothesis --model provider/model
    python scripts/agent_run.py --command daily-review --dry-run
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from env import load_env  # noqa: E402

DEFAULT_LOG_DIR = ROOT / "state" / "agent_runs"
ENV_FILES = (ROOT / ".env", ROOT.parent / ".env")


def build_command(command: str, model: str | None = None, title: str | None = None) -> list[str]:
    cmd = ["opencode", "run", "--command", command]
    if model:
        cmd += ["--model", model]
    if title:
        cmd += ["--title", title]
    return cmd


def run_agent(
    command: str,
    model: str | None = None,
    timeout: int = 900,
    log_dir: Path | None = None,
    runner=None,
) -> dict:
    runner = runner or subprocess.run
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target_dir = Path(log_dir or DEFAULT_LOG_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    log_path = target_dir / f"{stamp}-{command}.md"
    cmd = build_command(command, model, f"autotrader-{command}-{stamp}")
    started = time.time()
    try:
        proc = runner(
            cmd,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        code = proc.returncode
        out = proc.stdout or ""
        err = proc.stderr or ""
    except FileNotFoundError:
        code, out, err = 127, "", "opencode no está instalado o no está en PATH"
    except subprocess.TimeoutExpired:
        code, out, err = 124, "", f"timeout de {timeout}s"

    elapsed = time.time() - started
    log_path.write_text(
        f"# agent run: {command}\n\n"
        f"- command: `{' '.join(cmd)}`\n"
        f"- exit: {code}\n"
        f"- seconds: {elapsed:.1f}\n\n"
        f"## stdout\n\n{out}\n\n## stderr\n\n{err}\n",
        encoding="utf-8",
    )
    return {"exit": code, "log": str(log_path), "seconds": round(elapsed, 1), "stdout": out, "stderr": err}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Ejecuta un comando de OpenCode en modo headless y guarda el log.")
    parser.add_argument("--command", default="daily-review")
    parser.add_argument("--model", default=None, help="provider/model (opcional)")
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--dry-run", action="store_true", help="solo imprime el comando")
    args = parser.parse_args(argv)

    if args.dry_run:
        print(" ".join(build_command(args.command, args.model)))
        return 0

    load_env(*ENV_FILES)
    result = run_agent(args.command, model=args.model, timeout=args.timeout)
    print(f"exit={result['exit']} seconds={result['seconds']} log={result['log']}")
    return 0 if result["exit"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
