"""Tests for scripts/runner_failover.py (offline: a fake gh stands in for GitHub)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import runner_failover as fo  # noqa: E402

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
SLUG = "o/alpha"


def iso(minutes_ago: float) -> str:
    return (NOW - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def result(out: str = "", rc: int = 0, err: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], rc, out, err)


def run_row(run_id: int, status: str, age: float, conclusion: str = "", took: float = 600) -> dict:
    created = NOW - timedelta(minutes=age)
    return {
        "databaseId": run_id,
        "status": status,
        "conclusion": conclusion,
        "event": "push",
        "createdAt": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "updatedAt": (created + timedelta(seconds=took)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


class FakeGh:
    """CI_RUNS_ON and run lists per repository; records every mutating call."""

    def __init__(self, variables: dict[str, str] | None = None, runs: dict[str, list[dict]] | None = None):
        self.variables = dict(variables or {})
        self.runs = runs or {}
        self.fail_runs = False
        self.mutations: list[list[str]] = []

    def __call__(self, cmd: list[str]) -> subprocess.CompletedProcess:
        if cmd[:2] == ["gh", "api"]:
            slug = "/".join(cmd[2].split("/")[1:3])
            if slug in self.variables:
                return result(self.variables[slug] + "\n")
            return result(rc=1, err="HTTP 404: Not Found")
        if cmd[:3] == ["gh", "run", "list"]:
            if self.fail_runs:
                return result(rc=1, err="rate limited")
            return result(json.dumps(self.runs.get(cmd[cmd.index("--repo") + 1], [])))
        slug = cmd[cmd.index("--repo") + 1]
        self.mutations.append(cmd)
        if cmd[:3] == ["gh", "variable", "set"]:
            self.variables[slug] = cmd[cmd.index("--body") + 1]
        elif cmd[:3] == ["gh", "variable", "delete"]:
            self.variables.pop(slug, None)
        return result()


def args(tmp_path: Path, **over) -> argparse.Namespace:
    base = dict(
        state_dir=tmp_path, stuck_minutes=10, refused_seconds=15, cooldown_minutes=120, dry_run=False
    )
    return argparse.Namespace(**{**base, **over})


def enroll_azure(tmp_path: Path, *slugs: str) -> None:
    (tmp_path / "azure-enrolled.json").write_text(json.dumps({"repositories": list(slugs)}))


def state(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "failover.json").read_text())


def test_healthy_hosted_repository_is_left_alone(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(1, "in_progress", 2), run_row(2, "completed", 60, "success")]})
    assert fo.tick([SLUG], args(tmp_path), gh, NOW) == []
    assert gh.mutations == []


def test_a_briefly_queued_run_is_not_stuck(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(1, "queued", 3)]})
    assert fo.tick([SLUG], args(tmp_path), gh, NOW) == []


def test_stuck_hosted_run_moves_to_azure_when_enrolled(tmp_path):
    enroll_azure(tmp_path, SLUG)
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    lines = fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert gh.variables[SLUG] == "alpha-azure"
    assert ["gh", "run", "cancel", "7", "--repo", SLUG] in gh.mutations
    assert ["gh", "run", "rerun", "7", "--repo", SLUG] in gh.mutations
    assert lines and "moved alpha to azure" in lines[0]
    assert state(tmp_path)["repos"][SLUG]["pool"] == "azure"
    assert "hosted" in state(tmp_path)["unhealthy"]


def test_azure_is_skipped_when_not_enrolled(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert gh.variables[SLUG] == "alpha-ci"


def test_refused_runs_count_as_stuck(tmp_path):
    for case in (run_row(5, "completed", 4, "startup_failure", took=2), run_row(5, "completed", 4, "failure", took=3)):
        tmp = tmp_path / str(case["conclusion"])
        gh = FakeGh(runs={SLUG: [case]})
        fo.tick([SLUG], args(tmp), gh, NOW)
        assert gh.variables[SLUG] == "alpha-ci"


def test_an_ordinary_failure_is_not_refusal(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(5, "completed", 4, "failure", took=240)]})
    assert fo.tick([SLUG], args(tmp_path), gh, NOW) == []
    assert SLUG not in gh.variables


def test_old_refusals_are_ignored(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(5, "completed", 300, "startup_failure", took=2)]})
    assert fo.tick([SLUG], args(tmp_path), gh, NOW) == []


def test_unhealthy_pool_is_skipped_for_the_next_repository(tmp_path):
    other = "o/beta"
    enroll_azure(tmp_path, SLUG, other)
    gh = FakeGh(variables={SLUG: "alpha-azure"}, runs={SLUG: [run_row(1, "queued", 30)], other: [run_row(2, "queued", 30)]})
    fo.save_state(
        tmp_path,
        {"repos": {SLUG: {"pool": "azure", "since": iso(40)}}, "unhealthy": {}},
    )
    fo.tick([SLUG, other], args(tmp_path), gh, NOW)
    assert gh.variables[SLUG] == "alpha-ci"  # azure stuck -> local
    assert gh.variables[other] == "beta-ci"  # hosted stuck, azure now marked unhealthy -> local


def test_nothing_left_in_the_chain_leaves_the_pool_alone(tmp_path):
    gh = FakeGh(variables={SLUG: "alpha-ci"}, runs={SLUG: [run_row(1, "queued", 30)]})
    fo.save_state(tmp_path, {"repos": {SLUG: {"pool": "local", "since": iso(40)}}, "unhealthy": {}})
    lines = fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert gh.variables[SLUG] == "alpha-ci"
    assert "no healthy pool" in lines[0]


def test_returns_to_hosted_after_the_cooldown_when_idle(tmp_path):
    gh = FakeGh(variables={SLUG: "alpha-ci"}, runs={SLUG: [run_row(1, "completed", 60, "success")]})
    fo.save_state(tmp_path, {"repos": {SLUG: {"pool": "local", "since": iso(130)}}, "unhealthy": {}})
    lines = fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert SLUG not in gh.variables
    assert SLUG not in state(tmp_path)["repos"]
    assert "back to hosted" in lines[0]


def test_stays_on_the_fallback_inside_the_cooldown_or_while_busy(tmp_path):
    fo.save_state(tmp_path, {"repos": {SLUG: {"pool": "local", "since": iso(30)}}, "unhealthy": {}})
    gh = FakeGh(variables={SLUG: "alpha-ci"}, runs={SLUG: []})
    assert fo.tick([SLUG], args(tmp_path), gh, NOW) == []
    fo.save_state(tmp_path, {"repos": {SLUG: {"pool": "local", "since": iso(130)}}, "unhealthy": {}})
    gh = FakeGh(variables={SLUG: "alpha-ci"}, runs={SLUG: [run_row(1, "in_progress", 1)]})
    assert fo.tick([SLUG], args(tmp_path), gh, NOW) == []
    assert gh.variables[SLUG] == "alpha-ci"


def test_does_not_return_to_hosted_while_hosted_is_marked_unhealthy(tmp_path):
    until = (NOW + timedelta(minutes=30)).isoformat()
    fo.save_state(
        tmp_path, {"repos": {SLUG: {"pool": "local", "since": iso(130)}}, "unhealthy": {"hosted": until}}
    )
    gh = FakeGh(variables={SLUG: "alpha-ci"}, runs={SLUG: []})
    assert fo.tick([SLUG], args(tmp_path), gh, NOW) == []


def test_pools_chosen_by_hand_and_custom_runners_are_never_touched(tmp_path):
    gh = FakeGh(
        variables={SLUG: "alpha-ci", "o/beta": "self-hosted-box"},
        runs={SLUG: [run_row(1, "queued", 99)], "o/beta": [run_row(2, "queued", 99)]},
    )
    assert fo.tick([SLUG, "o/beta"], args(tmp_path), gh, NOW) == []
    assert gh.mutations == []


def test_a_pool_changed_by_hand_is_forgotten(tmp_path):
    fo.save_state(tmp_path, {"repos": {SLUG: {"pool": "azure", "since": iso(10)}}, "unhealthy": {}})
    gh = FakeGh(variables={SLUG: "alpha-ci"}, runs={SLUG: [run_row(1, "queued", 99)]})
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert SLUG not in state(tmp_path)["repos"]
    assert gh.mutations == []


def test_unreadable_run_state_never_moves_a_repository(tmp_path):
    gh = FakeGh()
    gh.fail_runs = True
    lines = fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert gh.mutations == []
    assert "could not read run state" in lines[0]


def test_dry_run_changes_nothing(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    lines = fo.tick([SLUG], args(tmp_path, dry_run=True), gh, NOW)
    assert gh.mutations == []
    assert not (tmp_path / "failover.json").exists()
    assert lines[0].startswith("would move alpha to local")
