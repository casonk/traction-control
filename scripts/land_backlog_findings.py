#!/usr/bin/env python3
"""Land uncommitted ``BACKLOG.md`` findings through a branch and pull request.

The bug sweep's agent appends findings to each reviewed repository's ``BACKLOG.md``. Left there, the checkout is
dirty and every job that needs a clean tree skips it. For each repository named, when ``BACKLOG.md`` is the only
change, this commits it on a new branch from the default branch (in a temporary worktree), pushes it, opens a
pull request, and only then restores the checkout. Anything else is left untouched and reported. It runs after the
agent, outside the agent's sandbox, and uses the repository's own commit hooks.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

FILE = "BACKLOG.md"
TITLE = "docs: record bug sweep findings in the backlog"
Runner = Callable[[list[str], Path], "subprocess.CompletedProcess[str]"]


def run_command(command: list[str], cwd: Path) -> "subprocess.CompletedProcess[str]":
    try:
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=300, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(command, 1, "", str(exc))


class LandError(Exception):
    pass


def must(runner: Runner, cwd: Path, *command: str) -> str:
    result = runner(list(command), cwd)
    if result.returncode != 0:
        raise LandError(f"{' '.join(command[:3])}: {(result.stderr or result.stdout).strip()[:300]}")
    return result.stdout


def land(repo: Path, branch: str, runner: Runner = run_command) -> tuple[bool, str] | None:
    """None when the checkout is clean; otherwise (landed, pull request URL or why it was left)."""
    try:
        changed = [line[3:] for line in must(runner, repo, "git", "status", "--porcelain").splitlines()]
        if not changed:
            return None
        if changed != [FILE]:
            return False, f"left as is, not only {FILE} changed: {', '.join(changed)}"
        head = runner(["git", "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"], repo)
        base = head.stdout.strip().removeprefix("origin/") or "main"
        must(runner, repo, "git", "fetch", "--quiet", "origin", base)
        with tempfile.TemporaryDirectory(prefix="backlog-findings-") as tmp:
            tree, patch = Path(tmp, "tree"), Path(tmp, "findings.patch")
            patch.write_text(must(runner, repo, "git", "diff", "HEAD", "--", FILE), encoding="utf-8")
            must(runner, repo, "git", "worktree", "add", "--quiet", "-b", branch, str(tree), f"origin/{base}")
            try:
                must(runner, tree, "git", "apply", "--3way", str(patch))
                must(runner, tree, "git", "commit", "--quiet", "-m", TITLE, "--", FILE)
                must(runner, tree, "git", "push", "--quiet", "origin", branch)
                url = must(runner, tree, "gh", "pr", "create", "--base", base, "--head", branch, "--title", TITLE,
                           "--body", "Findings from the scheduled bug sweep. Review before merging.").strip()
            finally:
                runner(["git", "worktree", "remove", "--force", str(tree)], repo)
                runner(["git", "branch", "--quiet", "-D", branch], repo)
        must(runner, repo, "git", "checkout", "--quiet", "HEAD", "--", FILE)
    except LandError as exc:
        return False, str(exc)
    return True, url


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--candidates", type=Path, required=True, help="the sweep's candidates.tsv")
    args = parser.parse_args(argv)
    branch = f"docs/bug-sweep-{time.strftime('%Y%m%d-%H%M%S')}"
    failed = 0
    rows = args.candidates.read_text(encoding="utf-8").splitlines()[1:]
    for row in rows:
        fields = row.split("\t")
        if len(fields) < 2 or fields[0] != "candidate":
            continue
        outcome = land(args.root / fields[1], branch)
        if outcome is None:
            continue
        landed, detail = outcome
        failed += not landed
        print(f"{fields[1]}: {'opened' if landed else 'NOT landed:'} {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
