"""The bug sweep's BACKLOG.md findings land through a branch and pull request, leaving the checkout clean."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import land_backlog_findings as land  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch):
    for name, value in {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }.items():
        monkeypatch.setenv(name, value)


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def checkout(tmp_path):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    repo = tmp_path / "repo"
    subprocess.run(["git", "clone", "-q", str(origin), str(repo)], check=True, capture_output=True)
    (repo / "BACKLOG.md").write_text("## Pending\n\n## Done\n")
    (repo / "code.py").write_text("x = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "a")
    git(repo, "push", "-q", "origin", "HEAD:main")
    return repo


def runner(prs: list[list[str]], fail_pr: bool = False):
    def run(command, cwd):
        if command[0] == "gh":
            prs.append(command)
            return subprocess.CompletedProcess(command, int(fail_pr), "https://example.invalid/pr/1\n", "boom")
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)

    return run


FINDING = "## Pending\n\n- [ ] [bug-sweep:2026-01-01] a finding\n\n## Done\n"


def test_a_finding_lands_on_a_branch_and_the_checkout_is_clean(checkout):
    (checkout / "BACKLOG.md").write_text(FINDING)
    prs: list[list[str]] = []
    ok, message = land.land(checkout, "docs/bug-sweep-x", runner(prs))
    assert ok, message
    assert git(checkout, "status", "--porcelain") == ""
    assert "a finding" in git(checkout, "show", "origin/docs/bug-sweep-x:BACKLOG.md")
    assert "a finding" not in git(checkout, "show", "origin/main:BACKLOG.md")
    assert prs[0][:3] == ["gh", "pr", "create"]
    assert len(git(checkout, "worktree", "list").splitlines()) == 1
    assert "docs/bug-sweep-x" not in git(checkout, "branch", "--list")


def test_the_finding_stays_in_the_checkout_when_no_pull_request_opens(checkout):
    (checkout / "BACKLOG.md").write_text(FINDING)
    ok, message = land.land(checkout, "docs/bug-sweep-x", runner([], fail_pr=True))
    assert not ok and "boom" in message
    assert (checkout / "BACKLOG.md").read_text() == FINDING
    assert len(git(checkout, "worktree", "list").splitlines()) == 1


def test_other_changes_are_left_for_a_person(checkout):
    (checkout / "BACKLOG.md").write_text(FINDING)
    (checkout / "code.py").write_text("x = 2\n")
    ok, message = land.land(checkout, "docs/bug-sweep-x", runner([]))
    assert not ok and "code.py" in message
    assert (checkout / "BACKLOG.md").read_text() == FINDING


def test_a_clean_checkout_needs_nothing(checkout):
    assert land.land(checkout, "docs/bug-sweep-x", runner([])) is None
