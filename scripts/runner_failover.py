#!/usr/bin/env python3
"""Keep private-repository CI on GitHub-hosted runners, and fail over when they cannot run it.

Hosted runners are the default for every private repository (no ``CI_RUNS_ON`` variable). When a
repository's CI is not getting a runner, ``tick`` (what the timer calls) moves that one repository
down the chain, one step at a time::

    hosted  ->  azure  ->  local

A repository counts as *stuck* when one of its workflow runs has been queued for ``--stuck-minutes``
(no runner picked it up) or when a recent run was refused at once, which is how an exhausted Actions
allowance or a payment problem shows up (``startup_failure``, or a failure within ``--refused-seconds``).
The pool it was stuck on is marked unhealthy for ``--cooldown-minutes`` so the next repository skips it
instead of waiting through it too. Azure is only used for a repository that has a recorded scale set
(``runner_pool.py enroll azure``); the local K3s scale set is the last resort.

Failover only manages repositories it moved itself, and repositories still on hosted. A pool you chose by hand
(``runner_pool.py set local``) is left alone. After ``--cooldown-minutes`` on a fallback pool, and only while
that repository has no queued or running work, it goes back to hosted. Its stuck or refused runs are
re-queued once on the new pool; if that fails too, the next tick moves it again.

Commands:

- ``status``: each repository's pool, the failover state, and which pools are marked unhealthy.
- ``tick``: detect, move, re-queue and restore (``--dry-run`` reports without changing GitHub or state).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runner_pool as pool  # noqa: E402

CHAIN = (pool.HOSTED, "azure", "local")
STATE_NAME = "failover.json"
DEFAULT_STUCK_MINUTES = 10
DEFAULT_REFUSED_SECONDS = 15
DEFAULT_COOLDOWN_MINUTES = 120
REFUSED_WINDOW_MINUTES = 30
RUN_FIELDS = "databaseId,status,conclusion,event,createdAt,updatedAt"
Runner = pool.Runner


def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@dataclass
class Health:
    """Runs that show a repository is not getting a runner."""

    queued: list[int] = field(default_factory=list)  # stuck in the queue
    refused: list[int] = field(default_factory=list)  # turned away at once
    busy: bool = False  # anything queued or running at all

    @property
    def stuck(self) -> bool:
        return bool(self.queued or self.refused)


def list_runs(slug: str, runner: Runner, status: str | None = None) -> list[dict] | None:
    command = ["gh", "run", "list", "--repo", slug, "--limit", "20", "--json", RUN_FIELDS]
    if status:
        command += ["--status", status]
    result = runner(command)
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout or "[]")
    except ValueError:
        return None
    return data if isinstance(data, list) else None


def health(slug: str, runner: Runner, now: datetime, args: argparse.Namespace) -> Health | None:
    """None when GitHub could not be asked: an unknown state never moves a repository."""
    runs = list_runs(slug, runner)
    if runs is None:
        return None
    report = Health()
    for run in runs:
        created = parse_time(run["createdAt"])
        status = run.get("status")
        if status in ("queued", "waiting", "pending", "in_progress"):
            report.busy = True
        if status == "queued" and now - created >= timedelta(minutes=args.stuck_minutes):
            report.queued.append(run["databaseId"])
        elif status == "completed" and now - created <= timedelta(minutes=REFUSED_WINDOW_MINUTES):
            took = (parse_time(run["updatedAt"]) - created).total_seconds()
            if run.get("conclusion") == "startup_failure" or (
                run.get("conclusion") == "failure" and took <= args.refused_seconds
            ):
                report.refused.append(run["databaseId"])
    return report


# --- state -------------------------------------------------------------------


def load_state(state_dir: Path) -> dict:
    try:
        data = json.loads((state_dir / STATE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("repos", {})  # slug -> {"pool": ..., "since": iso}
    data.setdefault("unhealthy", {})  # pool -> iso time until which it is skipped
    return data


def save_state(state_dir: Path, state: dict) -> None:
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state_dir / STATE_NAME
    path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)


def is_unhealthy(state: dict, name: str, now: datetime) -> bool:
    until = state["unhealthy"].get(name)
    return bool(until) and parse_time(until) > now


def next_pool(slug: str, current: str, state: dict, now: datetime, enrolled_azure: set[str]) -> str | None:
    """The next healthy pool after *current* in the chain, or None when none is left."""
    for name in CHAIN[CHAIN.index(current) + 1 :]:
        if name == "azure" and slug not in enrolled_azure:
            continue
        if not is_unhealthy(state, name, now):
            return name
    return None


# --- actions -----------------------------------------------------------------


def move(slug: str, target: str, state_dir: Path, runner: Runner) -> None:
    ((_, value),) = pool.plan_set([slug], target, state_dir)
    pool.set_variable(slug, value, runner)


def requeue(slug: str, run_ids: Sequence[int], runner: Runner) -> None:
    """Cancel runs that never started and run them again, so they read the new CI_RUNS_ON."""
    for run_id in run_ids:
        runner(["gh", "run", "cancel", str(run_id), "--repo", slug])
        runner(["gh", "run", "rerun", str(run_id), "--repo", slug])


def tick(
    slugs: Sequence[str], args: argparse.Namespace, runner: Runner = pool.run, now: datetime | None = None
) -> list[str]:
    """One pass over *slugs*; returns human-readable lines describing what happened."""
    now = now or datetime.now(timezone.utc)
    state = load_state(args.state_dir)
    enrolled_azure = pool.load_enrolled(args.state_dir, "azure")
    lines: list[str] = []
    cooldown = timedelta(minutes=args.cooldown_minutes)

    def act(slug: str, target: str, why: str, rerun: Sequence[int] = ()) -> None:
        name = pool.short_name(slug)
        if args.dry_run:
            lines.append(f"would move {name} to {target}: {why}")
            return
        try:
            move(slug, target, args.state_dir, runner)
        except pool.PoolError as exc:
            lines.append(f"error: {exc}")
            return
        if target == pool.HOSTED:
            state["repos"].pop(slug, None)
        else:
            state["repos"][slug] = {"pool": target, "since": now.isoformat(timespec="seconds")}
        requeue(slug, rerun, runner)
        lines.append(f"moved {name} to {target}: {why}")

    for slug in slugs:
        name = pool.short_name(slug)
        try:
            current = pool.pool_of(slug, pool.get_variable(slug, runner))
        except pool.PoolError as exc:
            lines.append(f"error: {exc}")
            continue
        managed = slug in state["repos"]
        if current not in CHAIN or (current != pool.HOSTED and not managed):
            continue  # a custom runner, or a pool chosen by hand
        if managed and current != state["repos"][slug]["pool"]:
            state["repos"].pop(slug)  # someone changed it by hand since
            continue
        report = health(slug, runner, now, args)
        if report is None:
            lines.append(f"{name}: could not read run state, left on {current}")
            continue

        if report.stuck:
            state["unhealthy"][current] = (now + cooldown).isoformat(timespec="seconds")
            target = next_pool(slug, current, state, now, enrolled_azure)
            if target is None:
                lines.append(f"{name}: stuck on {current} and no healthy pool is left")
                continue
            reason = (
                f"{len(report.queued)} run(s) queued over {args.stuck_minutes} min, "
                f"{len(report.refused)} refused"
            )
            act(slug, target, f"{current} {reason}", [*report.queued, *report.refused])
        elif managed and not report.busy:
            since = parse_time(state["repos"][slug]["since"])
            if now - since >= cooldown and not is_unhealthy(state, pool.HOSTED, now):
                act(slug, pool.HOSTED, f"back to hosted after {args.cooldown_minutes} min on {current}")

    if not args.dry_run:
        save_state(args.state_dir, state)
    return lines


def cmd_status(slugs: Sequence[str], args: argparse.Namespace, runner: Runner) -> int:
    state = load_state(args.state_dir)
    now = datetime.now(timezone.utc)
    for slug, current, _ in pool.status(slugs, runner):
        entry = state["repos"].get(slug)
        note = f"  (failover since {entry['since']})" if entry else ""
        print(f"{pool.short_name(slug):<24} {current:<7}{note}")
    for name in CHAIN:
        if is_unhealthy(state, name, now):
            print(f"pool {name}: skipped until {state['unhealthy'][name]}")
    return 0


def main(argv: Sequence[str] | None = None, runner: Runner = pool.run, now: datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--private", type=Path, default=pool.REGISTRY_DIR / "private.local.json")
    parser.add_argument("--public", type=Path, default=pool.REGISTRY_DIR / "public.local.json")
    parser.add_argument("--local-private", type=Path, default=pool.REGISTRY_DIR / "local-private.local.json")
    parser.add_argument("--state-dir", type=Path, default=pool.DEFAULT_STATE_DIR)
    parser.add_argument("--repo", action="append", default=[], metavar="SLUG")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="show each repository's pool and the failover state")
    tick_parser = sub.add_parser("tick", help="detect stuck CI, move repositories, restore hosted")
    tick_parser.add_argument("--stuck-minutes", type=int, default=DEFAULT_STUCK_MINUTES)
    tick_parser.add_argument("--refused-seconds", type=int, default=DEFAULT_REFUSED_SECONDS)
    tick_parser.add_argument("--cooldown-minutes", type=int, default=DEFAULT_COOLDOWN_MINUTES)
    tick_parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        slugs = pool.select(pool.private_slugs(args.private, args.public, args.local_private), args.repo)
        if args.command == "status":
            return cmd_status(slugs, args, runner)
        for line in tick(slugs, args, runner, now):
            print(line, file=sys.stderr if line.startswith("error:") else sys.stdout)
        return 0
    except pool.PoolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
