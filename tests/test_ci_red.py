"""A default branch that stays red is reported, and a run that never got a runner is told apart."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ci_red  # noqa: E402

DAY = 86400
NOW = 2_000_000_000
HEADER = "status\trepo_rel\trepo_slug\tbranch\thead_sha\trun_ids\tworkflows\turls\treason\n"


def inventory(tmp_path: Path, *rows: tuple[str, str]) -> Path:
    path = tmp_path / "inventory.tsv"
    path.write_text(HEADER + "".join(f"{status}\t{rel}\to/{rel}\tmain\t-\t-\t-\t-\t-\n" for status, rel in rows))
    return path


def test_a_repository_is_reported_only_once_it_stays_red(tmp_path):
    sent: list[str] = []

    def send(subject, body, **_kwargs):
        sent.append(body)
        return True

    ci_red.record(inventory(tmp_path, ("candidate", "a"), ("no_runner", "b"), ("candidate", "c")), tmp_path, now=NOW)
    ci_red.report(tmp_path, now=NOW + DAY, send=send)
    assert sent == []
    # A run that says nothing (dirty, pending, error) neither clears nor restarts the clock; green does.
    ci_red.record(inventory(tmp_path, ("error", "a"), ("no_runner", "b"), ("clean", "c")), tmp_path, now=NOW + 4 * DAY)
    ci_red.report(tmp_path, now=NOW + 4 * DAY, send=send)
    ci_red.report(tmp_path, now=NOW + 5 * DAY, send=send)
    assert len(sent) == 1
    assert "a: red for 4 days (a job failed)" in sent[0]
    assert "b: red for 4 days (no runner took the job)" in sent[0]
    assert "c:" not in sent[0]


def discover(tmp_path: Path, jobs: list[dict]) -> str:
    """Run the discovery pass over one dirty checkout whose head run failed; return its inventory."""
    repo = tmp_path / "portfolio" / "app"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", "git@github.com:o/app.git"], check=True)
    subprocess.run(["git", "-C", str(repo), "symbolic-ref", "refs/remotes/origin/HEAD",
                    "refs/remotes/origin/main"], check=True)
    (repo / "wip.txt").write_text("uncommitted\n")
    runs = [{"databaseId": 1, "headSha": "abc", "status": "completed", "conclusion": "failure",
             "url": "u", "workflowName": "CI"}]
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (tmp_path / "runs.json").write_text(json.dumps(runs))
    (tmp_path / "jobs.json").write_text(json.dumps({"jobs": jobs}))
    stub = bin_dir / "gh"
    stub.write_text(f'#!/usr/bin/env bash\ncase "$1 $2" in\n  "run list") cat "{tmp_path}/runs.json" ;;\n'
                    f'  "run view") cat "{tmp_path}/jobs.json" ;;\nesac\n')
    stub.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "AGENTIC_SKIP_PROCESS_CHECK": "1",
           "AGENTIC_STATE_DIR": str(tmp_path / "state")}
    result = subprocess.run(
        ["bash", str(SCRIPTS / "ci_repair_agentic.sh"), "--discovery-only",
         "--portfolio-root", str(tmp_path / "portfolio"), "--log-dir", str(tmp_path / "logs")],
        capture_output=True, text=True, env=env, timeout=120,
    )  # fmt: skip
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "state" / ci_red.STATE).exists()
    return (tmp_path / "logs" / "latest-inventory.tsv").read_text()


def test_discovery_sees_a_dirty_checkout(tmp_path):
    jobs = [{"conclusion": "failure", "steps": [{"name": "test"}]}]
    assert "\ncandidate\tapp\t" in discover(tmp_path, jobs)


def test_discovery_tells_a_missing_runner_from_a_failure(tmp_path):
    jobs = [{"conclusion": "success", "steps": [{"name": "x"}]}, {"conclusion": "failure", "steps": []}]
    assert "\nno_runner\tapp\t" in discover(tmp_path, jobs)
