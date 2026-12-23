#!/usr/bin/env python3
"""Land uncommitted ``BACKLOG.md`` findings through a branch and pull request.

The bug sweep's agent appends findings to each reviewed repository's ``BACKLOG.md``. Left there, the checkout is
dirty and every job that needs a clean tree skips it. For each repository named, when ``BACKLOG.md`` is the only
change, this commits it on a new branch from the default branch (in a temporary worktree), pushes it, opens a
pull request, and only then restores the checkout. Anything else is left untouched and reported. It runs after the
agent, outside the agent's sandbox, and uses the repository's own commit hooks.

Security findings are never published for a repository that is not verified private (listed as private in the
visibility registry and reported PRIVATE by GitHub). There, only new items marked ``[non-security]`` that also
pass a wording screen are landed; every other edit goes to an owner-only local report, and any other change the
agent made beside such a finding is stashed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repository_visibility as visibility  # noqa: E402

REGISTRY_DIR = Path(__file__).resolve().parents[1] / "config" / "repository-visibility"
SAFE_TAG = "[non-security]"
ITEM = re.compile(r"^- \[[ x]\] ")
SECURITY = re.compile(
    r"secur|vulnerab|exploit|attack|malicious|untrusted|inject|travers|symlink|sanitiz|escap|\bauth|credential|"
    r"password|passphrase|secret|token|api.?key|private.?key|\bkeys?\b|cookie|session|permission|privilege|sudo|"
    r"\broot\b|world.?(read|writ)|chmod|\b0o?[67][0-7]{2}\b|encrypt|decrypt|\btls\b|\bssl\b|certificate|signature|"
    r"\bpin\b|leak|disclos|expos|private|sensitive|personal|bypass|spoof|forg(e|ed|ery)|tamper|arbitrary|"
    r"\bxss\b|csrf|ssrf|\brce\b|\bcve\b|denial.of.service|overflow|deserializ|pickle|\beval\b|redirect|\bcors\b",
    re.IGNORECASE,
)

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


def verified_private(repo: Path, runner: Runner = run_command, registry_dir: Path = REGISTRY_DIR) -> bool:
    """True only when every address of ``origin`` is registered private and GitHub agrees. Anything else is False."""
    local = registry_dir / "local-private.local.json"
    try:
        pair = visibility.load_pair(
            registry_dir / "private.local.json",
            registry_dir / "public.local.json",
            local if local.is_file() else None,
        )
        urls = must(runner, repo, "git", "remote", "get-url", "--all", "origin").split()
        urls += must(runner, repo, "git", "remote", "get-url", "--push", "--all", "origin").split()
        slugs = {visibility._normalize_github_remote(url) for url in urls}
        registered = {entry.slug.casefold() for entry in pair.private.repositories}
        if not slugs or any(slug is None or slug.casefold() not in registered for slug in slugs):
            return False
        for slug in slugs:
            seen = json.loads(must(runner, repo, "gh", "repo", "view", slug, "--json", "visibility"))
            if seen.get("visibility") != "PRIVATE":
                return False
    except (visibility.RegistryError, LandError, OSError, ValueError, AttributeError):
        return False
    return bool(slugs)


def items(text: str) -> list[tuple[str, list[str]]]:
    """The backlog items of a file as (section heading, lines): a list line and the indented lines under it."""
    found: list[tuple[str, list[str]]] = []
    section, block = "", None
    for line in text.split("\n"):
        if ITEM.match(line):
            block = [line]
            found.append((section, block))
        elif block is not None and line.startswith((" ", "\t")) and line.strip():
            block.append(line)
        else:
            block = None
            if line.startswith("## "):
                section = line
    return found


def publishable(before: str, after: str) -> tuple[str, int]:
    """``before`` plus the new items of ``after`` that may be published, and how many new items may not.

    Nothing else from ``after`` is carried over, so an edit that is not a clearly ordinary new item cannot leak.
    """
    old = {block[0] for _, block in items(before)}
    lines = before.split("\n")
    withheld = 0
    for section, block in reversed(items(after)):
        if block[0] in old:
            continue
        text = "\n".join(block)
        ordinary = (
            "[bug-sweep:" in block[0]
            and SAFE_TAG in block[0]
            and not SECURITY.search(text.replace(SAFE_TAG, ""))
            and section in lines
        )
        if not ordinary:
            withheld += 1
            continue
        at = lines.index(section) + 1
        if at < len(lines) and not lines[at]:
            at += 1
        lines[at:at] = [*block, ""]
    return "\n".join(lines), withheld


def write_private(path: Path, text: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as stream:
        stream.write(text)


def withhold(repo: Path, report: Path, runner: Runner = run_command, since: str = "") -> str:
    """Take everything unpublishable out of an unverified-private checkout. Returns a summary, "" when nothing was.

    The report is written before anything is removed. ``since`` is the commit checked out before the review.
    """
    notes = []
    if since and must(runner, repo, "git", "rev-parse", "HEAD").strip() != since:
        made = must(runner, repo, "git", "log", "-p", f"{since}..HEAD", "--", FILE)
        if "[bug-sweep:" in made:  # the agent committed findings itself; keep them on a local ref only
            write_private(report.with_suffix(".commits.patch"), made)
            must(runner, repo, "git", "update-ref", f"refs/bug-sweep/{report.parent.parent.name}", "HEAD")
            must(runner, repo, "git", "reset", "--quiet", "--keep", since)
            notes.append("the agent's commits were moved to a local ref")
    if not must(runner, repo, "git", "status", "--porcelain", "--", FILE).strip():
        return "; ".join(notes)
    before = must(runner, repo, "git", "show", f"HEAD:{FILE}")
    after = (repo / FILE).read_text(encoding="utf-8")
    kept, withheld = publishable(before, after)
    if kept == after:
        return "; ".join(notes)
    write_private(report, must(runner, repo, "git", "diff", "HEAD", "--", FILE))
    (repo / FILE).write_text(kept, encoding="utf-8")
    notes.append(f"{withheld} finding(s) and any other backlog edits kept only in {report}")
    others = [line for line in must(runner, repo, "git", "status", "--porcelain").splitlines() if line[3:] != FILE]
    if withheld and others:
        must(runner, repo, "git", "stash", "push", "--quiet", "--include-untracked", "-m",
             "bug sweep: changes withheld with a finding", "--", *[line[3:] for line in others])
        notes.append("other changes are in `git stash`")
    return "; ".join(notes)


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
    parser.add_argument("--root", type=Path)
    parser.add_argument("--candidates", type=Path, help="the sweep's inventory or candidates file")
    parser.add_argument("--report-dir", type=Path, help="owner-only, for withheld findings")
    parser.add_argument("--heads", type=Path, help="repo_rel and commit before the review, tab separated")
    parser.add_argument("--is-private", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.is_private:
        return 0 if verified_private(args.is_private) else 1
    if not (args.root and args.candidates and args.report_dir):
        parser.error("--root, --candidates and --report-dir are required")
    heads = {}
    if args.heads and args.heads.is_file():
        heads = dict(line.split("\t", 1) for line in args.heads.read_text(encoding="utf-8").splitlines())
    branch = f"docs/bug-sweep-{time.strftime('%Y%m%d-%H%M%S')}"
    failed = 0
    rows = args.candidates.read_text(encoding="utf-8").splitlines()[1:]  # the inventory or its candidates
    for row in rows:
        fields = row.split("\t")
        # A checkout that was already dirty holds someone else's edits and is never touched.
        if len(fields) < 2 or fields[0] not in {"candidate", "skip"} or "dirty before review" in fields[-1]:
            continue
        repo = args.root / fields[1]
        if not verified_private(repo):
            report = args.report_dir / (fields[1].replace("/", "__") + ".diff")
            try:
                summary = withhold(repo, report, since=heads.get(fields[1], ""))
            except (LandError, OSError) as exc:
                failed += 1
                print(f"{fields[1]}: NOT landed: could not withhold findings: {exc}")
                continue
            if summary:
                print(f"{fields[1]}: withheld (public or unverified repository): {summary}")
        outcome = land(repo, branch)
        if outcome is None:
            continue
        landed, detail = outcome
        failed += not landed
        print(f"{fields[1]}: {'opened' if landed else 'NOT landed:'} {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
