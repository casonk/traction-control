#!/usr/bin/env python3
"""Report default branches that stay red.

The CI discovery pass records its inventory here (``record``); ``job_guard_notify.py`` calls ``report`` from its
timer. A repository is reported once it has been red for ``DAYS``, and again weekly while it stays so. ``no_runner``
rows, where no job ever ran a step, are named apart from failing jobs.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_runs  # noqa: E402

STATE = "ci-red.json"
DAYS = 3
REPEAT_SECONDS = 7 * 86400
RED = {"candidate": "a job failed", "no_runner": "no runner took the job"}
GREEN = {"clean", "no_ci"}  # any other status says nothing about the branch


def load(state_dir: Path) -> dict:
    try:
        data = json.loads((state_dir / STATE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(state_dir: Path, state: dict) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    staging = state_dir / (STATE + ".tmp")
    staging.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(staging, state_dir / STATE)


def record(inventory: Path, state_dir: Path, *, now: float | None = None) -> None:
    now = time.time() if now is None else now
    state = load(state_dir)
    with inventory.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE):
            rel, status = row["repo_rel"], row["status"]
            if status in RED:
                entry = state.setdefault(rel, {"since": now})
                entry["why"] = RED[status]
            elif status in GREEN:
                state.pop(rel, None)
    save(state_dir, state)


def report(
    state_dir: Path = agent_runs.DEFAULT_DIR,
    *,
    now: float | None = None,
    send: Callable[..., bool] | None = None,
) -> list[str]:
    now = time.time() if now is None else now
    state = load(state_dir)
    red = {rel: e for rel, e in sorted(state.items()) if now - e["since"] >= DAYS * 86400}
    lines = [f"{rel}: red for {(now - e['since']) / 86400:.0f} days ({e['why']})" for rel, e in red.items()]
    due = [line for line, e in zip(lines, red.values(), strict=True) if now - e.get("alerted", 0) >= REPEAT_SECONDS]
    if not due:
        return lines
    if send is None:
        import owner_alert

        send = owner_alert.send
    if send("Default branch CI stays red", "\n".join(due), prefix="CI_RED_NOTIFY"):
        for entry in red.values():
            entry["alerted"] = now
        save(state_dir, state)
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--state-dir", type=Path, default=agent_runs.DEFAULT_DIR)
    parser.add_argument("--record", type=Path, help="a discovery inventory.tsv")
    args = parser.parse_args(argv)
    if args.record:
        record(args.record, args.state_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
