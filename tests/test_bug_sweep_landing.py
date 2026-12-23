"""bug_sweep_agentic.sh hands the agent's backlog edits to the landing step."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bug_sweep_agentic.sh"


def sweep(tmp_path, entry: str):
    repo = tmp_path / "portfolio" / "app"
    repo.mkdir(parents=True)
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    (repo / "app.py").write_text("x = 1\n")
    (repo / "BACKLOG.md").write_text("## Pending\n")
    for command in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "a"]):
        subprocess.run(["git", "-C", str(repo), *command], env=env, check=True)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "claude"
    stub.write_text(
        "#!/usr/bin/env bash\n"
        f'[[ "$*" == *--add-dir* ]] && sed -i "1a - [ ] [bug-sweep:2026-01-01] {entry}" "{repo}/BACKLOG.md"\necho ok\n'
    )
    stub.chmod(0o755)
    env.update(
        PATH=f"{bin_dir}:{env['PATH']}",
        AGENTIC_SKIP_PROCESS_CHECK="1",
        AGENTIC_QUIET_SECONDS="0",
        AGENTIC_STATE_DIR=str(tmp_path / "agent-runs"),
    )
    result = subprocess.run(
        ["bash", str(SCRIPT), "--provider", "claude",
         "--portfolio-root", str(tmp_path / "portfolio"), "--log-dir", str(tmp_path / "logs")],
        capture_output=True, text=True, env=env, timeout=120,
    )  # fmt: skip
    return repo, result


def test_a_finding_that_cannot_be_landed_fails_the_run(tmp_path):
    repo, result = sweep(tmp_path, "off by one [non-security]")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "app: NOT landed" in result.stdout  # no origin to push to
    assert "off by one" in (repo / "BACKLOG.md").read_text()


def test_a_security_finding_stays_local_and_the_checkout_is_clean(tmp_path):
    repo, result = sweep(tmp_path, "password is logged")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "app: withheld (public or unverified repository)" in result.stdout
    status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True)
    assert status.stdout == ""
    [report] = (tmp_path / "logs").glob("*/withheld/*.diff")
    assert "password is logged" in report.read_text()
    assert report.stat().st_mode & 0o777 == 0o600
    assert (tmp_path / "logs").stat().st_mode & 0o777 == 0o700
