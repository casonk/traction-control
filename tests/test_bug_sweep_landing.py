"""bug_sweep_agentic.sh hands the agent's backlog edits to the landing step."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bug_sweep_agentic.sh"


def test_a_finding_that_cannot_be_landed_fails_the_run(tmp_path):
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
        f'[[ "$*" == *--add-dir* ]] && echo "- [ ] finding" >> "{repo}/BACKLOG.md"\necho ok\n'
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
    assert result.returncode == 1, result.stdout + result.stderr
    assert "app: NOT landed" in result.stdout  # no origin to push to
    assert "finding" in (repo / "BACKLOG.md").read_text()
