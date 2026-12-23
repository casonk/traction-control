"""A deferred or skipped agent run is recorded as not done, and a long streak of them is reported."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import agent_runs  # noqa: E402

LIB = SCRIPTS / "lib" / "agentic_provider.sh"
DAY = 86400
NOW = 2_000_000_000


def _job(tmp_path: Path, body: str) -> str:
    """Run *body* as an agent job script and return what it recorded."""
    script = tmp_path / "demo_agentic.sh"
    script.write_text(f'#!/usr/bin/env bash\nset -euo pipefail\nsource "{LIB}"\n{body}\n')
    state = tmp_path / "state"
    env = {**os.environ, "AGENTIC_STATE_DIR": str(state), "AGENTIC_SKIP_PROCESS_CHECK": "1"}
    subprocess.run(["bash", str(script)], env=env, check=False, capture_output=True, timeout=60)
    record = state / "demo_agentic.tsv"
    return record.read_text() if record.exists() else ""


def test_a_deferred_run_is_recorded_as_not_done(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "editing.txt").write_text("x")
    _, outcome, reason = _job(tmp_path, f'agentic_defer_if_busy "{repo}"').strip().split("\t")
    assert outcome == "deferred" and "editing.txt" in reason


def test_a_provider_run_is_recorded_as_done_or_failed(tmp_path):
    body = 'PROVIDER=claude\nrun_claude() { return %d; }\nagentic_run_with_fallback "%s" claude || true'
    assert "\tdone\t" in _job(tmp_path, body % (0, tmp_path / "out"))
    assert "\tfailed\t" in _job(tmp_path, body % (3, tmp_path / "out")).splitlines()[-1]


def _record(state: Path, job: str, *entries: tuple[float, str]) -> None:
    state.mkdir(exist_ok=True)
    (state / f"{job}.tsv").write_text("".join(f"{int(NOW - age * DAY)}\t{kind}\twhy\n" for age, kind in entries))


def test_only_a_long_streak_without_real_work_is_stale(tmp_path):
    _record(tmp_path, "stuck", (30, "done"), (9, "deferred"), (1, "skipped"))
    _record(tmp_path, "recent", (9, "deferred"), (2, "done"), (1, "deferred"))
    _record(tmp_path, "never", (10, "skipped"))
    _record(tmp_path, "quiet", (90, "done"))
    assert [job for job, *_ in agent_runs.stale(tmp_path, NOW, 7)] == ["never", "stuck"]


def test_the_alert_is_sent_once_a_week_per_streak(tmp_path):
    _record(tmp_path, "stuck", (9, "deferred"))
    sent: list[str] = []

    def sender(subject, body, **_kwargs):
        sent.append(body)
        return True

    agent_runs.report(tmp_path, now=NOW, send=sender)
    agent_runs.report(tmp_path, now=NOW + 60, send=sender)
    assert len(sent) == 1 and "stuck" in sent[0] and "why" in sent[0]
    agent_runs.report(tmp_path, now=NOW + 8 * DAY, send=sender)
    assert len(sent) == 2


def test_a_new_worktree_is_not_a_recent_edit_but_a_commit_is(tmp_path):
    main = tmp_path / "main"
    subprocess.run(["git", "init", "-q", str(main)], check=True)
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null"]
    (main / "f").write_text("x")
    subprocess.run(["git", "-C", str(main), "add", "f"], check=True)
    subprocess.run(["git", "-C", str(main), *identity, "commit", "-qm", "a"], check=True)
    tree = tmp_path / "tree"
    subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", str(tree), "-b", "b"], check=True)
    time.sleep(0.01)

    def busy() -> int:
        env = {**os.environ, "AGENTIC_SKIP_PROCESS_CHECK": "1"}
        command = f'source "{LIB}"; agentic_checkout_busy "{tree}"'
        return subprocess.run(["bash", "-c", command], env=env, capture_output=True, timeout=60).returncode

    assert busy() == 1
    subprocess.run(["git", "-C", str(tree), *identity, "commit", "-qm", "b", "--allow-empty"], check=True)
    assert busy() == 0
