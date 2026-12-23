"""Real-Git tests for portfolio_purge: what it removes, and what it must not."""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import branch_inventory  # noqa: E402
import portfolio_purge as purge  # noqa: E402

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def sh(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env={**os.environ, **GIT_ENV},
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


class PortfolioPurgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._env = dict(os.environ)
        os.environ.update(GIT_ENV)
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name).resolve()
        self.origin = root / "origin.git"
        self.repo = root / "portfolio" / "group" / "repo"
        self.repo.parent.mkdir(parents=True)
        sh(root, "init", "--quiet", "--bare", "--initial-branch=main", str(self.origin))
        sh(root, "clone", "--quiet", str(self.origin), str(self.repo))
        (self.repo / "README.md").write_text("base\n", encoding="utf-8")
        sh(self.repo, "add", "README.md")
        sh(self.repo, "commit", "--quiet", "-m", "base")
        sh(self.repo, "push", "--quiet", "-u", "origin", "HEAD:main")
        sh(self.repo, "checkout", "--quiet", "-B", "main", "origin/main")

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._env)
        self.temporary.cleanup()

    # -- helpers ---------------------------------------------------------

    def branches(self) -> set[str]:
        return set(sh(self.repo, "branch", "--format=%(refname:short)").splitlines())

    def worktrees(self) -> set[str]:
        lines = sh(self.repo, "worktree", "list", "--porcelain").splitlines()
        return {Path(x.split(" ", 1)[1]).name for x in lines if x.startswith("worktree ")}

    def squash_merged_branch(self, name: str) -> None:
        """A branch whose change reached main as a different (squash) commit."""
        sh(self.repo, "checkout", "--quiet", "-b", name)
        (self.repo / f"{name}.txt").write_text("feature\n", encoding="utf-8")
        sh(self.repo, "add", ".")
        sh(self.repo, "commit", "--quiet", "-m", f"work on {name}")
        sh(self.repo, "checkout", "--quiet", "main")
        sh(self.repo, "merge", "--quiet", "--squash", name)
        sh(self.repo, "commit", "--quiet", "-m", f"{name} (squashed)")
        sh(self.repo, "push", "--quiet", "origin", "main")

    def unmerged_branch(self, name: str) -> None:
        sh(self.repo, "checkout", "--quiet", "-b", name)
        filename = name.replace("/", "-") + ".txt"
        (self.repo / filename).write_text("not on main\n", encoding="utf-8")
        sh(self.repo, "add", ".")
        sh(self.repo, "commit", "--quiet", "-m", f"work on {name}")
        sh(self.repo, "checkout", "--quiet", "main")

    def add_worktree(self, name: str, branch: str) -> Path:
        path = self.repo / ".claude" / "worktrees" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        sh(self.repo, "worktree", "add", "--quiet", str(path), branch)
        return path

    def run_purge(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = purge.main(["--repo", str(self.repo), "--no-gh", *args])
        return code, out.getvalue()

    # -- branches --------------------------------------------------------

    def test_dry_run_reports_but_changes_nothing(self) -> None:
        self.squash_merged_branch("done")
        code, output = self.run_purge()
        self.assertEqual(code, 0)
        self.assertIn("would remove: repo: branch done", output)
        self.assertIn("dry run", output)
        self.assertIn("done", self.branches())

    def test_squash_merged_branch_is_deleted(self) -> None:
        # `git branch -d` refuses this branch; it is the common case.
        self.squash_merged_branch("done")
        code, _ = self.run_purge("--apply")
        self.assertEqual(code, 0)
        self.assertEqual(self.branches(), {"main"})

    def test_branch_with_unmerged_work_is_kept(self) -> None:
        self.unmerged_branch("wip")
        code, output = self.run_purge("--apply", "--verbose")
        self.assertEqual(code, 0)
        self.assertIn("wip", self.branches())
        self.assertIn("kept: repo: branch wip (needs-pr", output)

    def test_checked_out_branch_is_never_deleted(self) -> None:
        self.squash_merged_branch("done")
        sh(self.repo, "checkout", "--quiet", "done")
        self.run_purge("--apply")
        self.assertIn("done", self.branches())

    # -- backup branches -------------------------------------------------

    def test_backup_branch_is_kept_when_expiry_is_not_requested(self) -> None:
        self.unmerged_branch("legacy/offline-main-20200101")
        code, output = self.run_purge("--apply", "--verbose")
        self.assertEqual(code, 0)
        self.assertIn("legacy/offline-main-20200101", self.branches())
        self.assertNotIn("backup expires", output)

    def test_expired_backup_branch_is_deleted_despite_unmerged_work(self) -> None:
        self.unmerged_branch("legacy/offline-main-20200101")
        code, output = self.run_purge("--apply", "--expire-backups-after-days", "90")
        self.assertEqual(code, 0)
        self.assertEqual(self.branches(), {"main"})
        self.assertIn("expired backup", output)
        self.assertIn("was needs-pr", output)

    def test_recent_backup_branch_is_kept_and_reports_time_left(self) -> None:
        # The tip commit is seconds old and so is the name stamp.
        import datetime

        stamp = datetime.date.today().strftime("%Y%m%d")
        name = f"legacy/offline-main-{stamp}"
        self.unmerged_branch(name)
        code, output = self.run_purge(
            "--apply", "--verbose", "--expire-backups-after-days", "90"
        )
        self.assertEqual(code, 0)
        self.assertIn(name, self.branches())
        self.assertIn("backup expires in", output)

    def test_backup_age_comes_from_the_name_stamp_not_the_tip_commit(self) -> None:
        # Committed seconds ago, but stamped as taken years ago: the stamp wins,
        # because the tip's date is the age of the work, not of the backup.
        self.unmerged_branch("legacy/saved-20200101")
        age = purge.backup_age_days(self.repo, "legacy/saved-20200101", purge.time.time())
        self.assertGreater(age, 365)

    def test_unstamped_backup_falls_back_to_the_tip_commit_date(self) -> None:
        self.unmerged_branch("legacy/unstamped")
        age = purge.backup_age_days(self.repo, "legacy/unstamped", purge.time.time())
        self.assertLess(age, 1)
        code, _ = self.run_purge("--apply", "--expire-backups-after-days", "90")
        self.assertEqual(code, 0)
        self.assertIn("legacy/unstamped", self.branches())

    def test_expiry_never_reaches_branches_outside_the_backup_prefix(self) -> None:
        self.unmerged_branch("wip-20200101")
        code, _ = self.run_purge("--apply", "--expire-backups-after-days", "90")
        self.assertEqual(code, 0)
        self.assertIn("wip-20200101", self.branches())

    def test_custom_backup_prefix_replaces_the_default(self) -> None:
        self.unmerged_branch("backup/old-20200101")
        self.unmerged_branch("legacy/old-20200101")
        code, _ = self.run_purge(
            "--apply", "--expire-backups-after-days", "90", "--backup-prefix", "backup/"
        )
        self.assertEqual(code, 0)
        self.assertEqual(self.branches(), {"main", "legacy/old-20200101"})

    def test_expired_backup_is_only_reported_in_a_dry_run(self) -> None:
        self.unmerged_branch("legacy/offline-main-20200101")
        code, output = self.run_purge("--expire-backups-after-days", "90")
        self.assertEqual(code, 0)
        self.assertIn("would remove: repo: branch legacy/offline-main-20200101", output)
        self.assertIn("legacy/offline-main-20200101", self.branches())

    def test_unsafe_expiry_settings_are_refused(self) -> None:
        self.unmerged_branch("wip")
        for args in (
            ("--expire-backups-after-days", "0"),
            ("--expire-backups-after-days", "90", "--backup-prefix", ""),
        ):
            code, _ = self.run_purge("--apply", *args)
            self.assertEqual(code, 2)
            self.assertIn("wip", self.branches())

    # -- worktrees -------------------------------------------------------

    def test_old_clean_merged_worktree_is_removed_with_its_branch(self) -> None:
        self.squash_merged_branch("done")
        path = self.add_worktree("old", "done")
        code, _ = self.run_purge("--apply", "--min-age-days", "0")
        self.assertEqual(code, 0)
        self.assertFalse(path.exists())
        self.assertEqual(self.branches(), {"main"})

    def test_recent_worktree_is_kept_by_the_age_guard(self) -> None:
        # Clean and "merged", but created seconds ago: someone's work starting.
        self.squash_merged_branch("done")
        path = self.add_worktree("fresh", "done")
        _, output = self.run_purge("--apply", "--verbose")
        self.assertTrue(path.exists())
        self.assertIn("newer than 3 days", output)
        self.assertIn("done", self.branches())

    def test_inspecting_a_worktree_does_not_touch_its_index(self) -> None:
        # A plain `git status` rewrites the index. If the purge did that, every
        # run would reset the evidence of how old a worktree is.
        self.squash_merged_branch("done")
        path = self.add_worktree("old", "done")
        index = Path(sh(path, "rev-parse", "--absolute-git-dir")) / "index"
        os.utime(index, (1_000_000_000, 1_000_000_000))
        self.run_purge("--verbose")
        self.assertEqual(index.stat().st_mtime, 1_000_000_000)

    def test_dirty_worktree_is_kept(self) -> None:
        self.squash_merged_branch("done")
        path = self.add_worktree("dirty", "done")
        (path / "scratch.txt").write_text("unsaved\n", encoding="utf-8")
        _, output = self.run_purge("--apply", "--min-age-days", "0", "--verbose")
        self.assertTrue(path.exists())
        self.assertIn("uncommitted changes", output)
        self.assertIn("done", self.branches())

    def test_locked_worktree_is_kept(self) -> None:
        self.squash_merged_branch("done")
        path = self.add_worktree("held", "done")
        sh(self.repo, "worktree", "lock", str(path))
        _, output = self.run_purge("--apply", "--min-age-days", "0", "--verbose")
        self.assertTrue(path.exists())
        self.assertIn("(locked)", output)

    def test_worktree_on_unmerged_branch_is_kept(self) -> None:
        self.unmerged_branch("wip")
        path = self.add_worktree("active", "wip")
        self.run_purge("--apply", "--min-age-days", "0")
        self.assertTrue(path.exists())
        self.assertIn("wip", self.branches())
        self.assertIn("active", self.worktrees())

    # -- orphaned worktrees ----------------------------------------------

    def orphan(self, name: str) -> Path:
        """A worktree whose admin record is gone, as after moving the repo."""
        self.squash_merged_branch(f"{name}-branch")
        path = self.add_worktree(name, f"{name}-branch")
        admin = Path(sh(path, "rev-parse", "--absolute-git-dir"))
        # Simulate the move. Both halves of the link named the old location:
        # the admin record pointed at the worktree's old path, and the
        # worktree's .git file pointed at the old admin directory.
        old_root = Path(self.temporary.name) / "old-location"
        (admin / "gitdir").write_text(f"{old_root / name / '.git'}\n", encoding="utf-8")
        (path / ".git").write_text(
            f"gitdir: {old_root / '.git' / 'worktrees' / name}\n", encoding="utf-8"
        )
        sh(self.repo, "worktree", "prune")
        self.assertNotIn(name, self.worktrees())
        return path

    def test_orphan_with_only_committed_content_is_reported_not_deleted(self) -> None:
        path = self.orphan("lost")
        code, output = self.run_purge("--apply", "--min-age-days", "0")
        self.assertEqual(code, 0)
        self.assertTrue(path.exists(), "an orphan must never be deleted")
        self.assertIn("needs attention: repo: orphaned worktree", output)
        self.assertIn("every file is ignored or already in git history", output)

    def test_orphan_with_an_untracked_file_is_flagged_as_unsaved(self) -> None:
        path = self.orphan("lost")
        (path / "notes.txt").write_text("never committed\n", encoding="utf-8")
        _, output = self.run_purge("--apply", "--min-age-days", "0")
        self.assertTrue((path / "notes.txt").exists())
        self.assertIn("1 file(s) not saved in git: notes.txt", output)

    def test_orphan_with_an_uncommitted_edit_is_flagged_as_unsaved(self) -> None:
        path = self.orphan("lost")
        (path / "README.md").write_text("edited but not committed\n", encoding="utf-8")
        _, output = self.run_purge("--min-age-days", "0")
        self.assertIn("1 file(s) not saved in git: README.md", output)

    def test_ignored_files_in_an_orphan_do_not_count_as_unsaved(self) -> None:
        (self.repo / ".gitignore").write_text("results/\n", encoding="utf-8")
        sh(self.repo, "add", ".gitignore")
        sh(self.repo, "commit", "--quiet", "-m", "ignore results")
        sh(self.repo, "push", "--quiet", "origin", "main")
        path = self.orphan("lost")
        (path / "results").mkdir()
        (path / "results" / "run.log").write_text("regenerable\n", encoding="utf-8")
        _, output = self.run_purge("--min-age-days", "0")
        self.assertIn("every file is ignored or already in git history", output)

    def test_plain_directory_beside_worktrees_is_not_called_an_orphan(self) -> None:
        stray = self.repo / ".claude" / "worktrees" / "just-a-folder"
        stray.mkdir(parents=True)
        (stray / "file.txt").write_text("x\n", encoding="utf-8")
        _, output = self.run_purge("--apply", "--min-age-days", "0")
        self.assertNotIn("orphaned worktree", output)
        self.assertTrue(stray.exists())

    def test_live_worktree_is_not_reported_as_an_orphan(self) -> None:
        self.unmerged_branch("wip")
        self.add_worktree("active", "wip")
        _, output = self.run_purge("--min-age-days", "0")
        self.assertNotIn("orphaned worktree", output)

    # -- remote branches -------------------------------------------------

    def test_remote_branches_are_untouched_unless_requested(self) -> None:
        sh(self.repo, "push", "--quiet", "origin", "main:refs/heads/leftover")
        sh(self.repo, "fetch", "--quiet", "origin")
        self.run_purge("--apply")
        self.assertIn("leftover", sh(self.repo, "ls-remote", "--heads", "origin"))

    def test_remote_branch_with_nothing_new_is_deleted_on_request(self) -> None:
        sh(self.repo, "push", "--quiet", "origin", "main:refs/heads/leftover")
        self.unmerged_branch("wip")
        sh(self.repo, "push", "--quiet", "origin", "wip")
        sh(self.repo, "fetch", "--quiet", "origin")
        code, _ = self.run_purge("--apply", "--remote-branches")
        self.assertEqual(code, 0)
        heads = sh(self.repo, "ls-remote", "--heads", "origin")
        self.assertNotIn("leftover", heads)
        self.assertIn("refs/heads/wip", heads)
        self.assertIn("refs/heads/main", heads)


    # -- merged pull requests ----------------------------------------------

    def merged_pr(self, branch: str) -> list[dict]:
        head = sh(self.repo, "rev-parse", branch)
        merge = sh(self.repo, "rev-parse", "main")
        return [{"state": "MERGED", "headRefOid": head, "mergeCommit": {"oid": merge}}]

    def test_merged_pr_accounts_only_for_what_it_merged(self) -> None:
        self.squash_merged_branch("done")
        rows = self.merged_pr("done")
        (self.repo / "done.txt").write_text("changed on main since\n", encoding="utf-8")
        sh(self.repo, "commit", "--quiet", "-am", "main moves on")
        sh(self.repo, "push", "--quiet", "origin", "main")
        with mock.patch.object(branch_inventory, "pr_rows", return_value=rows):
            self.assertEqual(branch_inventory.classify(self.repo, "done", True)[0], "merged")
            sh(self.repo, "checkout", "--quiet", "done")
            (self.repo / "later.txt").write_text("added after the merge\n", encoding="utf-8")
            sh(self.repo, "add", ".")
            sh(self.repo, "commit", "--quiet", "-m", "after the merge")
            sh(self.repo, "checkout", "--quiet", "main")
            self.assertNotIn(branch_inventory.classify(self.repo, "done", True)[0], purge.REMOVABLE)

    def test_undecided_branches_are_written_for_review(self) -> None:
        self.unmerged_branch("wip")
        self.unmerged_branch("legacy/keep")
        review = Path(self.temporary.name) / "review.tsv"
        self.run_purge("--review-file", str(review))
        rows = [line.split("\t") for line in review.read_text(encoding="utf-8").splitlines()[1:]]
        self.assertEqual([(row[1], row[2], row[4]) for row in rows], [("local", "wip", "needs-pr")])


class PortfolioPurgeManifestTests(unittest.TestCase):
    """The scheduled job must point at real files and survive launchd's PATH."""

    REPO_ROOT = Path(__file__).resolve().parents[1]

    def setUp(self) -> None:
        try:
            import tomllib
        except ModuleNotFoundError:  # pragma: no cover - Python < 3.11
            self.skipTest("tomllib is unavailable")
        manifest = self.REPO_ROOT / "config" / "clockwork" / "portfolio-purge.toml"
        (self.job,) = tomllib.loads(manifest.read_text(encoding="utf-8"))["jobs"]

    def test_exec_start_names_an_executable_script(self) -> None:
        interpreter, script = self.job["exec_start"].split()
        self.assertEqual(interpreter, "/bin/bash")
        target = self.REPO_ROOT / script
        self.assertTrue(target.is_file(), target)
        self.assertTrue(os.access(target, os.X_OK), f"{target} is not executable")

    def test_schedule_is_weekly_and_cron_agrees_with_the_timer(self) -> None:
        self.assertEqual(self.job["timer"]["on_calendar"], "Sun *-*-* 04:30:00")
        self.assertEqual(self.job["cron"]["expression"], "30 4 * * 0")

    def test_launchd_path_reaches_homebrew(self) -> None:
        # launchd's default PATH has no Homebrew, so gh would not be found and
        # the purge would quietly stop recognising squash-merged branches.
        path = self.job["launchd"]["environment"]["PATH"].split(":")
        self.assertIn("/opt/homebrew/bin", path)
        self.assertLess(path.index("/opt/homebrew/bin"), path.index("/usr/bin"))

    def test_image_pruning_is_not_enabled_by_default(self) -> None:
        script = (self.REPO_ROOT / "scripts" / "portfolio-purge.sh").read_text(encoding="utf-8")
        self.assertIn("PORTFOLIO_PURGE_IMAGES:-0", script)
        self.assertIn("PORTFOLIO_PURGE_REMOTE_BRANCHES:-1", script)

if __name__ == "__main__":
    unittest.main()
