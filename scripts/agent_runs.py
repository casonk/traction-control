#!/usr/bin/env python3
"""Report scheduled agent jobs that have done no real work for too long.

A deferred or skipped run exits 0, so systemd shows success. ``scripts/lib/agentic_provider.sh`` therefore
records each run's outcome (``done``, ``deferred``, ``skipped`` or ``failed``) in one file per job, and this
reads them: a job is stale when it has had nothing but not-done runs for ``--days`` or more.

``job_guard_notify.py`` calls ``report`` from its timer, so no extra unit is needed. Run this by hand to list
the stale jobs.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

STATE_HOME = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
DEFAULT_DIR = Path(os.environ.get("AGENTIC_STATE_DIR", STATE_HOME / "traction-control" / "agent-runs"))
ALERTED = "alerted.json"
DEFAULT_DAYS = 7
REPEAT_SECONDS = 7 * 86400


def entries(path: Path) -> list[tuple[float, str, str]]:
    found = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t", 2)
        with contextlib.suppress(ValueError, IndexError):
            found.append((float(parts[0]), parts[1], parts[2] if len(parts) > 2 else ""))
    return found


def stale(state_dir: Path, now: float, days: float) -> list[tuple[str, float, str, str]]:
    """(job, days without work, latest outcome, its reason) for each stale job."""
    out = []
    for path in sorted(state_dir.glob("*.tsv")):
        streak: list[tuple[float, str, str]] = []
        for entry in entries(path):
            streak = [] if entry[1] == "done" else [*streak, entry]
        if streak and now - streak[0][0] >= days * 86400:
            out.append((path.stem, (now - streak[0][0]) / 86400, streak[-1][1], streak[-1][2]))
    return out


def report(
    state_dir: Path = DEFAULT_DIR,
    *,
    now: float | None = None,
    days: float = DEFAULT_DAYS,
    send: Callable[..., bool] | None = None,
) -> list[str]:
    """Alert on newly stale jobs (again after a week); returns the lines for the journal."""
    now = time.time() if now is None else now
    found = stale(state_dir, now, days) if state_dir.is_dir() else []
    if not found:
        return []
    lines = [f"{job}: no real work for {idle:.0f} days ({outcome}: {why})" for job, idle, outcome, why in found]
    try:
        sent = json.loads((state_dir / ALERTED).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        sent = {}
    due = [line for (job, *_), line in zip(found, lines, strict=True) if now - sent.get(job, 0) >= REPEAT_SECONDS]
    if not due:
        return lines
    if send is None:
        import owner_alert

        send = owner_alert.send
    if send("Scheduled agent jobs doing no work", "\n".join(due), prefix="AGENT_STALE_NOTIFY"):
        sent.update({job: now for job, *_ in found})
        (state_dir / ALERTED).write_text(json.dumps(sent, sort_keys=True) + "\n", encoding="utf-8")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--days", type=float, default=DEFAULT_DAYS)
    args = parser.parse_args(argv)
    found = stale(args.state_dir, time.time(), args.days) if args.state_dir.is_dir() else []
    for job, idle, outcome, why in found:
        print(f"{job}: no real work for {idle:.0f} days ({outcome}: {why})")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
