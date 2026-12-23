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
instead of waiting through it too. A fallback pool is also checked before anything is moved to it: the local pool
needs a ready ARC controller and a running listener for the repository's scale set, and the Azure VM must be one
``az`` can describe (deallocated is fine, the power timer starts it). A repository stuck on a pool that fails that
check, with no healthy pool after it, goes back to hosted. Whenever no pool works the owner is alerted, at most once
a day (``RUNNER_FAILOVER_NOTIFY_*`` targets, else the job guard's). Azure is only used for a repository that has a recorded scale set
(``runner_pool.py enroll azure``); the local K3s scale set is the last resort.

Failover only manages repositories it moved itself, and repositories still on hosted. A pool you chose by hand
(``runner_pool.py set local``) is left alone. After ``--cooldown-minutes`` on a fallback pool, and only while
that repository has no queued or running work, it goes back to hosted. Its stuck or refused runs are
re-queued once on the new pool, together with any other queued run; if that fails too, the next tick moves it again.
Runs are timed from the later of the move and their latest attempt, so the previous pool is never blamed on the new
one. A run is re-run only after its cancellation finishes; until then, or while GitHub refuses the re-run, it stays
pending in the state file and every tick tries again for ``REQUEUE_GIVE_UP_HOURS``.

Commands:

- ``status``: each repository's pool, the failover state, and which pools are marked unhealthy.
- ``tick``: detect, move, re-queue and restore (``--dry-run`` reports without changing GitHub or state).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import azure_runner_power as azure_power  # noqa: E402
import owner_alert  # noqa: E402
import runner_pool as pool  # noqa: E402
from arc_listener_backoff import CONTROLLER, NAMESPACE  # noqa: E402

CHAIN = (pool.HOSTED, "azure", "local")
STATE_NAME = "failover.json"
DEFAULT_STUCK_MINUTES = 10
DEFAULT_REFUSED_SECONDS = 15
DEFAULT_COOLDOWN_MINUTES = 120
REFUSED_WINDOW_MINUTES = 30
REQUEUE_GIVE_UP_HOURS = 24
POLL_TRIES = 6  # how long one tick waits for cancellations to finish
POLL_SECONDS = 5
ALERT_REPEAT_HOURS = 24
RUN_FIELDS = "databaseId,status,conclusion,event,createdAt,startedAt,updatedAt,attempt"
Runner = pool.Runner


def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@dataclass
class Health:
    """Runs that show a repository is not getting a runner."""

    queued: list[int] = field(default_factory=list)  # stuck in the queue
    refused: list[int] = field(default_factory=list)  # turned away at once
    busy: bool = False  # anything queued or running at all
    waiting: list[int] = field(default_factory=list)  # everything queued, stuck or not
    attempts: dict[int, int] = field(default_factory=dict)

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


def health(
    slug: str,
    runner: Runner,
    now: datetime,
    args: argparse.Namespace,
    since: datetime | None = None,
    requeued: dict[str, str] | None = None,
    pending: Sequence[str] = (),
) -> Health | None:
    """None when GitHub could not be asked: an unknown state never moves a repository.

    *since* is when the repository moved to its current pool, *requeued* when each run was last re-run and
    *pending* the runs still waiting to be re-run, which have not reached that pool yet.
    """
    runs = list_runs(slug, runner)
    if runs is None:
        return None
    report = Health()
    for run in runs:
        run_id = run["databaseId"]
        status = run.get("status")
        if status in ("queued", "waiting", "pending", "in_progress"):
            report.busy = True
        if str(run_id) in pending:
            continue
        report.attempts[run_id] = run.get("attempt") or 1
        # A re-run keeps createdAt; startedAt belongs to the latest attempt.
        started = max(parse_time(run[key]) for key in ("createdAt", "startedAt") if run.get(key))
        if status == "queued":
            report.waiting.append(run_id)
            asked = (requeued or {}).get(str(run_id))
            waited_from = max(t for t in (started, since, asked and parse_time(asked)) if t)
            if now - waited_from >= timedelta(minutes=args.stuck_minutes):
                report.queued.append(run_id)
        elif status == "completed" and now - started <= timedelta(minutes=REFUSED_WINDOW_MINUTES):
            if since and started < since:
                continue  # refused on the previous pool
            took = (parse_time(run["updatedAt"]) - started).total_seconds()
            if run.get("conclusion") == "startup_failure" or (
                run.get("conclusion") == "failure" and took <= args.refused_seconds
            ):
                report.refused.append(run_id)
    return report


# --- state -------------------------------------------------------------------


def load_state(state_dir: Path) -> dict:
    try:
        data = json.loads((state_dir / STATE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("repos", {})  # slug -> {"pool": ..., "since": iso}
    data.setdefault("unhealthy", {})  # pool -> iso time until which it is skipped
    data.setdefault("pending", {})  # slug -> {run id: {"asked": iso, "attempt": n}} still to be re-run
    data.setdefault("requeued", {})  # slug -> {run id: iso time it was re-run}
    return data


def save_state(state_dir: Path, state: dict) -> None:
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state_dir / STATE_NAME
    staging = path.with_name(path.name + ".tmp")
    staging.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    staging.chmod(0o600)
    os.replace(staging, path)


def is_unhealthy(state: dict, name: str, now: datetime) -> bool:
    until = state["unhealthy"].get(name)
    return bool(until) and parse_time(until) > now


def kubectl_json(arguments: list[str], runner: Runner) -> dict:
    result = runner(["kubectl", "-n", NAMESPACE, *arguments, "-o", "json"])
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[:120])
    return json.loads(result.stdout)


def pool_problem(name: str, slug: str, runner: Runner) -> str | None:
    """Why pool *name* cannot take *slug*'s work now; None when it can, or when the tool to ask is missing."""
    try:
        if name == "local":
            controller = kubectl_json(["get", f"deploy/{CONTROLLER}"], runner)
            if not controller.get("status", {}).get("readyReplicas"):
                return "the ARC controller has no ready replica"
            scale_set = pool.scale_set_name(name, slug)
            pods = kubectl_json(["get", "pods", "-l", f"actions.github.com/scale-set-name={scale_set}"], runner)
            listening = any(
                item.get("status", {}).get("phase") == "Running"
                and all(c.get("ready") for c in item["status"].get("containerStatuses", []))
                for item in pods.get("items", [])
            )
            return None if listening else f"no listener is running for {scale_set}"
        if name == "azure":
            group = os.environ.get("AZURE_RUNNER_GROUP", azure_power.DEFAULT_GROUP)
            vm = os.environ.get("AZURE_RUNNER_VM", azure_power.DEFAULT_VM)
            if azure_power.vm_state(group, vm, runner) == "unknown":
                return "the Azure VM state cannot be read"
    except FileNotFoundError:
        return None
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        return f"the pool cannot be asked: {exc}"
    return None


def next_pool(
    slug: str, current: str, state: dict, now: datetime, enrolled_azure: set[str], runner: Runner, lines: list[str]
) -> str | None:
    """The next pool after *current* in the chain that can take work, or None when none is left."""
    for name in CHAIN[CHAIN.index(current) + 1 :]:
        if name == "azure" and slug not in enrolled_azure:
            continue
        if is_unhealthy(state, name, now):
            continue
        problem = pool_problem(name, slug, runner)
        if problem is None:
            return name
        lines.append(f"{pool.short_name(slug)}: not using {name}: {problem}")
    return None


def alert_stranded(state: dict, stranded: Sequence[str], now: datetime, cooldown: timedelta, lines: list[str]) -> None:
    """Tell the owner that repositories have no working pool; again only after ALERT_REPEAT_HOURS."""
    if not stranded:
        seen = state.get("stranded_seen")
        if seen and now - parse_time(seen) >= cooldown:  # over for long enough that the next one is news
            state.pop("stranded_seen", None)
            state.pop("alerted", None)
        return
    state["stranded_seen"] = now.isoformat(timespec="seconds")
    sent = state.get("alerted")
    if sent and now - parse_time(sent) < timedelta(hours=ALERT_REPEAT_HOURS):
        return
    body = "No runner pool can take the work of:\n" + "\n".join(stranded)
    if owner_alert.send("CI runners: no working pool", body, prefix="RUNNER_FAILOVER_NOTIFY", log=lines.append):
        state["alerted"] = state["stranded_seen"]


# --- actions -----------------------------------------------------------------


def move(slug: str, target: str, state_dir: Path, runner: Runner) -> None:
    ((_, value),) = pool.plan_set([slug], target, state_dir)
    pool.set_variable(slug, value, runner)


def gh_run(command: list[str], runner: Runner) -> tuple[bool, str]:
    """(succeeded, output or error text) for one ``gh run`` call; a timeout is a failure."""
    try:
        result = runner(command)
    except subprocess.TimeoutExpired:
        return False, "timed out"
    if result.returncode != 0:
        return False, (result.stderr or result.stdout).strip()[:120]
    return True, result.stdout


def requeue(
    slug: str, state: dict, runner: Runner, now: datetime, lines: list[str], *, cancel: bool
) -> list[str]:
    """Re-run the pending runs that have finished, so they read the new CI_RUNS_ON.

    Unfinished runs are cancelled first when *cancel* is set. Returns the runs still finishing.
    """
    name = pool.short_name(slug)
    pending = state["pending"].get(slug, {})
    finishing = []
    for run_id, entry in list(pending.items()):
        if now - parse_time(entry["asked"]) >= timedelta(hours=REQUEUE_GIVE_UP_HOURS):
            del pending[run_id]
            lines.append(f"error: {name}: giving up on re-running run {run_id}; re-run it by hand")
            continue
        ok, text = gh_run(["gh", "run", "view", run_id, "--repo", slug, "--json", "status,attempt"], runner)
        try:
            run = json.loads(text) if ok else None
        except ValueError:
            run = None
        if not isinstance(run, dict):
            lines.append(f"error: {name}: cannot read run {run_id}, will retry: {text.strip()[:120]}")
            continue
        if (run.get("attempt") or 1) > entry["attempt"]:
            del pending[run_id]  # someone else re-ran it
        elif run.get("status") != "completed":
            finishing.append(run_id)
            if cancel:
                ok, text = gh_run(["gh", "run", "cancel", run_id, "--repo", slug], runner)
                if not ok:
                    lines.append(f"error: {name}: cannot cancel run {run_id}: {text}")
        else:
            ok, text = gh_run(["gh", "run", "rerun", run_id, "--repo", slug], runner)
            if ok:
                del pending[run_id]
                state["requeued"].setdefault(slug, {})[run_id] = now.isoformat(timespec="seconds")
                lines.append(f"{name}: re-queued run {run_id}")
            else:
                lines.append(f"error: {name}: cannot re-run run {run_id}, will retry: {text}")
    if not pending:
        state["pending"].pop(slug, None)
    return finishing


def drain(slug: str, state: dict, runner: Runner, now: datetime, lines: list[str]) -> None:
    """Cancel and re-run what is pending, waiting briefly for cancellations to finish."""
    finishing = requeue(slug, state, runner, now, lines, cancel=True)
    for _ in range(POLL_TRIES):
        if not finishing:
            return
        time.sleep(POLL_SECONDS)
        finishing = requeue(slug, state, runner, now, lines, cancel=False)
    if finishing:
        lines.append(
            f"{pool.short_name(slug)}: run(s) {', '.join(finishing)} still finishing; re-running on a later tick"
        )


def forget_old_requeues(state: dict, now: datetime) -> None:
    for slug, runs in list(state["requeued"].items()):
        for run_id, when in list(runs.items()):
            if now - parse_time(when) >= timedelta(hours=REQUEUE_GIVE_UP_HOURS):
                del runs[run_id]
        if not runs:
            del state["requeued"][slug]


def tick(
    slugs: Sequence[str], args: argparse.Namespace, runner: Runner = pool.run, now: datetime | None = None
) -> list[str]:
    """One pass over *slugs*; returns human-readable lines describing what happened."""
    now = now or datetime.now(timezone.utc)
    state = load_state(args.state_dir)
    enrolled_azure = pool.load_enrolled(args.state_dir, "azure")
    lines: list[str] = []
    stranded: list[str] = []
    cooldown = timedelta(minutes=args.cooldown_minutes)

    def save() -> None:
        if not args.dry_run:
            save_state(args.state_dir, state)

    def act(slug: str, current: str, target: str, why: str, rerun: dict[int, int] | None = None) -> None:
        name = pool.short_name(slug)
        if args.dry_run:
            lines.append(f"would move {name} to {target}: {why}")
            return
        stamp = now.isoformat(timespec="seconds")
        before = state["repos"].get(slug)
        queued_before = dict(state["pending"].get(slug, {}))
        if rerun:
            state["pending"].setdefault(slug, {}).update(
                {str(run_id): {"asked": stamp, "attempt": attempt} for run_id, attempt in rerun.items()}
            )
        if target != pool.HOSTED:
            # Recorded first: a move that times out may still have happened, and an unrecorded one
            # would look like a pool chosen by hand. "from" lets the next tick tell which it was.
            state["repos"][slug] = {"pool": target, "since": stamp, "from": current, "previous": before}
        save()
        try:
            move(slug, target, args.state_dir, runner)
        except pool.PoolError as exc:
            if before:
                state["repos"][slug] = before
            else:
                state["repos"].pop(slug, None)
            state["pending"][slug] = queued_before
            if not queued_before:
                del state["pending"][slug]
            save()
            lines.append(f"error: {exc}")
            return
        if target == pool.HOSTED:
            state["repos"].pop(slug, None)
        else:
            state["repos"][slug] = {"pool": target, "since": stamp}
        save()
        lines.append(f"moved {name} to {target}: {why}")
        if rerun:
            drain(slug, state, runner, now, lines)
            save()

    def check(slug: str) -> None:
        name = pool.short_name(slug)
        if not args.dry_run and slug in state["pending"]:
            drain(slug, state, runner, now, lines)
            save()
        try:
            current = pool.pool_of(slug, pool.get_variable(slug, runner))
        except pool.PoolError as exc:
            lines.append(f"error: {exc}")
            return
        entry = state["repos"].get(slug)
        if entry and "from" in entry:  # the last move was never confirmed
            if current == entry["pool"]:
                state["repos"][slug] = entry = {"pool": current, "since": entry["since"]}
            elif current == entry["from"]:
                entry = entry["previous"]
                if entry:
                    state["repos"][slug] = entry
                else:
                    del state["repos"][slug]
        managed = slug in state["repos"]
        if current not in CHAIN or (current != pool.HOSTED and not managed):
            return  # a custom runner, or a pool chosen by hand
        if managed and current != entry["pool"]:
            state["repos"].pop(slug)  # someone changed it by hand since
            return
        report = health(
            slug,
            runner,
            now,
            args,
            since=parse_time(entry["since"]) if managed else None,
            requeued=state["requeued"].get(slug),
            pending=tuple(state["pending"].get(slug, {})),
        )
        if report is None:
            lines.append(f"{name}: could not read run state, left on {current}")
            return

        if report.stuck:
            state["unhealthy"][current] = (now + cooldown).isoformat(timespec="seconds")
            target = next_pool(slug, current, state, now, enrolled_azure, runner, lines)
            reason = (
                f"{len(report.queued)} run(s) queued over {args.stuck_minutes} min, "
                f"{len(report.refused)} refused"
            )
            rerun = {run_id: report.attempts[run_id] for run_id in [*report.waiting, *report.refused]}
            if target is None:
                stranded.append(f"{name}: stuck on {current}")
                lines.append(f"{name}: stuck on {current} and no healthy pool is left")
                problem = pool_problem(current, slug, runner) if managed else None
                if problem is None or is_unhealthy(state, pool.HOSTED, now):
                    return
                # Waiting on a pool that cannot take work would keep the repository there for good.
                target = pool.HOSTED
                reason += f"; {problem}"
            act(slug, current, target, f"{current} {reason}", rerun)
        elif managed and not report.busy:
            since = parse_time(entry["since"])
            if now - since >= cooldown and not is_unhealthy(state, pool.HOSTED, now):
                why = f"back to hosted after {args.cooldown_minutes} min on {current}"
                act(slug, current, pool.HOSTED, why)

    for slug in slugs:
        try:
            check(slug)
        except subprocess.TimeoutExpired:
            lines.append(f"error: {pool.short_name(slug)}: gh timed out")

    if not args.dry_run:
        alert_stranded(state, stranded, now, cooldown, lines)
    forget_old_requeues(state, now)
    save()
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
