"""The bug sweep's BACKLOG.md findings land through a branch and pull request, leaving the checkout clean."""

from __future__ import annotations

import json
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


def registry(tmp_path: Path, private: list[str], public: list[str]) -> Path:
    directory = tmp_path / "registry"
    directory.mkdir(mode=0o700, exist_ok=True)
    for kind, slugs in (("private", private), ("public", public)):
        path = directory / f"{kind}.local.json"
        path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "registry_id": "00000000-0000-4000-8000-000000000000",
                    "generation": 1,
                    "visibility": kind,
                    "repositories": [{"id": f"R_{slug.replace('/', '_')}", "slug": slug} for slug in slugs],
                }
            )
        )
        path.chmod(0o600)
    return directory


@pytest.mark.parametrize(
    ("slug", "live", "expected"),
    [
        ("o/secret", "PRIVATE", True),
        ("o/secret", "PUBLIC", False),  # the registry is stale
        ("o/open", "PRIVATE", False),
        ("o/unlisted", "PRIVATE", False),
    ],
)
def test_private_needs_the_registry_and_github_to_agree(checkout, tmp_path, slug, live, expected):
    directory = registry(tmp_path, ["o/secret"], ["o/open"])
    git(checkout, "remote", "set-url", "origin", f"git@github.com:{slug}.git")

    def run(command, cwd):
        if command[0] == "gh":
            return subprocess.CompletedProcess(command, 0, json.dumps({"visibility": live}), "")
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)

    assert land.verified_private(checkout, run, directory) is expected
    assert land.verified_private(checkout, run, tmp_path / "no-registry") is False


ORDINARY = "- [ ] [bug-sweep:2026-01-01] off by one in the pager [non-security]\n  The last page is skipped."
BASE = "## Pending\n\n- [ ] an old item\n\n## Done\n"


@pytest.mark.parametrize(
    "item",
    [
        "- [ ] [bug-sweep:2026-01-01] unmarked finding",
        "- [ ] [bug-sweep:2026-01-01] path traversal in upload [non-security]",  # marked wrongly
        "- [ ] [bug-sweep:2026-01-01] a crash [non-security]\n  The error prints the password.",
    ],
)
def test_only_clearly_ordinary_new_items_are_publishable(item):
    after = BASE.replace("## Pending\n\n", f"## Pending\n\n{ORDINARY}\n\n{item}\n\n")
    kept, withheld = land.publishable(BASE, after)
    assert withheld == 1
    assert kept == BASE.replace("## Pending\n\n", f"## Pending\n\n{ORDINARY}\n\n")


def test_edits_outside_new_items_are_never_carried_over():
    after = BASE.replace("an old item", "an old item\n  which leaks the token") + "\nstray note\n"
    assert land.publishable(BASE, after)[0] == BASE


def test_a_withheld_finding_leaves_a_clean_checkout_and_a_private_report(checkout, tmp_path):
    before = (checkout / "BACKLOG.md").read_text()
    (checkout / "BACKLOG.md").write_text(FINDING)
    (checkout / "code.py").write_text("x = 2\n")
    report = tmp_path / "run" / "withheld" / "repo.diff"
    assert "kept only in" in land.withhold(checkout, report)
    assert git(checkout, "status", "--porcelain") == ""
    assert (checkout / "BACKLOG.md").read_text() == before
    assert "a finding" in report.read_text()
    assert "x = 2" in git(checkout, "stash", "show", "-p")


def test_a_finding_the_agent_committed_is_taken_back(checkout, tmp_path):
    since = git(checkout, "rev-parse", "HEAD").strip()
    (checkout / "BACKLOG.md").write_text(FINDING)
    git(checkout, "commit", "-qam", "b")
    land.withhold(checkout, tmp_path / "run" / "withheld" / "repo.diff", since=since)
    assert git(checkout, "rev-parse", "HEAD").strip() == since
    assert git(checkout, "status", "--porcelain") == ""
    assert "a finding" in git(checkout, "log", "-p", "-1", "refs/bug-sweep/run")
