"""A dirty repository must not stop template_consolidation_agentic.sh reviewing the others."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "template_consolidation_agentic.sh"


def _run(tmp_path: Path, stub_body: str = ""):
    portfolio = tmp_path / "portfolio"
    for name in ("clean", "dirty"):
        repo = portfolio / name
        repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (portfolio / "dirty" / "SECURITY.md").write_text("in progress\n", encoding="utf-8")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "claude"
    stub.write_text(
        '#!/usr/bin/env bash\nif [[ "$*" == *--print* ]]; then\n'
        f'  printf "%s\\n" "${{@: -1}}" > "{tmp_path}/prompt.txt"\n  {stub_body}\nfi\necho ok\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "AGENTIC_SKIP_PROCESS_CHECK": "1",
        "AGENTIC_QUIET_SECONDS": "0",
        "AGENTIC_STATE_DIR": str(tmp_path / "agent-runs"),
    }
    result = subprocess.run(
        [
            "bash", str(SCRIPT), "--provider", "claude",
            "--portfolio-root", str(portfolio), "--log-dir", str(tmp_path / "logs"),
        ],
        capture_output=True, text=True, env=env, timeout=120,
    )  # fmt: skip
    return result, tmp_path / "prompt.txt"


def test_the_agent_runs_with_dirty_repositories_off_limits(tmp_path):
    result, prompt = _run(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    off_limits = prompt.read_text(encoding="utf-8").split("Off limits for this run")[1]
    assert "- dirty" in off_limits
    assert "- clean" not in off_limits


def test_editing_an_off_limits_policy_file_fails_the_run(tmp_path):
    target = tmp_path / "portfolio" / "dirty" / "SECURITY.md"
    result, _ = _run(tmp_path, f'echo trampled >> "{target}"')
    assert result.returncode == 1, result.stdout + result.stderr
    assert "off-limits policy files changed" in result.stdout + result.stderr
