"""Tests for scripts/runner_failover.py (offline: a fake gh stands in for GitHub)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import runner_failover as fo  # noqa: E402



@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(fo, "POLL_SECONDS", 0, raising=False)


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
        self.slow_cancel = False  # cancellation accepted, run not finished yet
        self.reject_rerun = False
        self.time_out: str | None = None  # a slug whose calls time out
        self.mutations: list[list[str]] = []
        self.controller_ready = 1
        self.listener_phase = "Running"
        self.cluster_down = False
        self.vm = "PowerState/deallocated"

    def _run(self, slug: str, run_id: str) -> dict | None:
        return next((r for r in self.runs.get(slug, []) if str(r["databaseId"]) == run_id), None)

    def __call__(self, cmd: list[str]) -> subprocess.CompletedProcess:
        if self.time_out and any(self.time_out in part for part in cmd):
            raise subprocess.TimeoutExpired(cmd, 60)
        if cmd[0] == "kubectl":
            if self.cluster_down:
                return result(rc=1, err="connection refused")
            if "deploy/arc-gha-rs-controller" in cmd:
                return result(json.dumps({"status": {"readyReplicas": self.controller_ready}}))
            pod = {"status": {"phase": self.listener_phase, "containerStatuses": [{"ready": True}]}}
            return result(json.dumps({"items": [pod]}))
        if cmd[0] == "az":
            return result(self.vm + "\n") if self.vm else result(rc=1, err="not found")
        if cmd[:3] == ["gh", "run", "view"]:
            run = self._run(cmd[cmd.index("--repo") + 1], cmd[3])
            return result(json.dumps(run)) if run else result(rc=1, err="HTTP 404")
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
        elif cmd[:3] == ["gh", "run", "cancel"]:
            run = self._run(slug, cmd[3])
            if run and run["status"] == "completed":
                return result(rc=1, err="cannot cancel a completed run")
            if run and not self.slow_cancel:
                run.update(status="completed", conclusion="cancelled")
        elif cmd[:3] == ["gh", "run", "rerun"]:
            run = self._run(slug, cmd[3])
            if self.reject_rerun or (run and run["status"] != "completed"):
                return result(rc=1, err="run cannot be rerun")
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


def later(minutes: float) -> datetime:
    return NOW + timedelta(minutes=minutes)


def reruns(gh: FakeGh, run_id: int) -> int:
    return gh.mutations.count(["gh", "run", "rerun", str(run_id), "--repo", SLUG])


def test_a_requeued_run_is_timed_from_the_move_not_its_creation(tmp_path):
    enroll_azure(tmp_path, SLUG)
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    gh.runs[SLUG] = [run_row(7, "queued", 25)]  # re-run keeps createdAt
    assert fo.tick([SLUG], args(tmp_path), gh, later(5)) == []
    assert gh.variables[SLUG] == "alpha-azure"
    lines = fo.tick([SLUG], args(tmp_path), gh, later(11))  # still no runner: azure is at fault now
    assert "moved alpha to local" in lines[0]


def test_a_refused_run_from_the_previous_pool_is_not_blamed_on_the_new_one(tmp_path):
    enroll_azure(tmp_path, SLUG)
    gh = FakeGh(runs={SLUG: [run_row(5, "completed", 4, "startup_failure", took=2)]})
    gh.reject_rerun = True
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    fo.tick([SLUG], args(tmp_path), gh, later(5))
    assert gh.variables[SLUG] == "alpha-azure"


def test_a_re_run_refused_on_the_new_pool_is_detected_by_its_latest_attempt(tmp_path):
    enroll_azure(tmp_path, SLUG)
    gh = FakeGh(variables={SLUG: "alpha-azure"})
    fo.save_state(tmp_path, {"repos": {SLUG: {"pool": "azure", "since": iso(20)}}, "unhealthy": {}})
    row = run_row(5, "completed", 90, "failure", took=87 * 60 + 3)
    row["startedAt"] = iso(3)
    gh.runs[SLUG] = [row]
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert gh.variables[SLUG] == "alpha-ci"


def test_every_queued_run_is_requeued_when_the_repository_moves(tmp_path):
    enroll_azure(tmp_path, SLUG)
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25), run_row(8, "queued", 2)]})
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert reruns(gh, 7) == 1 and reruns(gh, 8) == 1


def test_a_run_still_cancelling_is_re_run_on_a_later_tick(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    gh.slow_cancel = True
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert reruns(gh, 7) == 0
    gh.runs[SLUG][0].update(status="completed", conclusion="cancelled")
    lines = fo.tick([SLUG], args(tmp_path), gh, later(5))
    assert reruns(gh, 7) == 1
    assert any("re-queued" in line for line in lines)
    fo.tick([SLUG], args(tmp_path), gh, later(10))
    assert reruns(gh, 7) == 1


def test_a_rejected_re_run_is_logged_and_retried_then_abandoned(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    gh.reject_rerun = True
    lines = fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert any(line.startswith("error:") and "7" in line for line in lines)
    gh.reject_rerun = False
    fo.tick([SLUG], args(tmp_path), gh, later(5))
    assert reruns(gh, 7) == 2
    assert state(tmp_path)["pending"] == {}

    other = tmp_path / "giving-up"
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    gh.reject_rerun = True
    fo.tick([SLUG], args(other), gh, NOW)
    lines = fo.tick([SLUG], args(other), gh, later(25 * 60))
    assert any("giving up" in line for line in lines)
    assert state(other)["pending"] == {}


def test_a_run_someone_else_re_ran_is_not_cancelled_again(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    gh.slow_cancel = True
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    gh.mutations.clear()
    gh.runs[SLUG][0].update(status="in_progress", attempt=2)
    fo.tick([SLUG], args(tmp_path), gh, later(5))
    assert gh.mutations == []
    assert state(tmp_path)["pending"] == {}


def test_a_timeout_on_one_repository_keeps_the_earlier_moves(tmp_path):
    other = "o/beta"
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    gh.time_out = other
    lines = fo.tick([SLUG, other], args(tmp_path), gh, NOW)
    assert state(tmp_path)["repos"][SLUG]["pool"] == "local"
    assert any(line.startswith("error:") and "beta" in line for line in lines)


@pytest.mark.parametrize("applied", [True, False])
def test_a_move_that_times_out_is_still_tracked(tmp_path, applied):
    enroll_azure(tmp_path, SLUG)
    gh = FakeGh(variables={SLUG: "alpha-azure"}, runs={SLUG: [run_row(1, "queued", 30)]})
    fo.save_state(tmp_path, {"repos": {SLUG: {"pool": "azure", "since": iso(40)}}, "unhealthy": {}})

    def runner(cmd):
        if cmd[:3] == ["gh", "variable", "set"]:
            if applied:
                gh(cmd)
            raise subprocess.TimeoutExpired(cmd, 60)
        return gh(cmd)

    fo.tick([SLUG], args(tmp_path), runner, NOW)
    gh.runs[SLUG] = []
    fo.tick([SLUG], args(tmp_path), gh, later(5))
    assert state(tmp_path)["repos"][SLUG]["pool"] == ("local" if applied else "azure")


def test_a_refused_move_leaves_the_state_as_it_was(tmp_path):
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})

    def runner(cmd):
        return result(rc=1, err="HTTP 403") if cmd[:3] == ["gh", "variable", "set"] else gh(cmd)

    lines = fo.tick([SLUG], args(tmp_path), runner, NOW)
    assert lines[0].startswith("error:")
    assert state(tmp_path)["repos"] == {}
    assert gh.mutations == []


# --- a pool that cannot take work --------------------------------------------


@pytest.fixture(autouse=True)
def alerts(monkeypatch):
    sent: list[tuple[str, str]] = []

    def fake(subject, body, **_kwargs):
        sent.append((subject, body))
        return True

    monkeypatch.setattr(fo.owner_alert, "send", fake)
    return sent


@pytest.mark.parametrize(
    "broken",
    [{"controller_ready": 0}, {"listener_phase": "Failed"}, {"cluster_down": True}],
    ids=["controller scaled to zero", "listener failed", "cluster unreachable"],
)
def test_a_local_pool_that_cannot_take_work_is_not_used(tmp_path, alerts, broken):
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    for name, value in broken.items():
        setattr(gh, name, value)
    lines = fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert gh.mutations == []
    assert any("no healthy pool" in line for line in lines)
    assert len(alerts) == 1 and "alpha" in alerts[0][1]


def test_an_azure_pool_whose_vm_cannot_be_read_is_skipped(tmp_path):
    enroll_azure(tmp_path, SLUG)
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    gh.vm = ""
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert gh.variables[SLUG] == "alpha-ci"


def test_a_repository_stranded_on_a_broken_pool_returns_to_hosted(tmp_path, alerts):
    gh = FakeGh(variables={SLUG: "alpha-ci"}, runs={SLUG: [run_row(1, "queued", 300)]})
    gh.controller_ready = 0
    fo.save_state(tmp_path, {"repos": {SLUG: {"pool": "local", "since": iso(200)}}, "unhealthy": {}})
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    assert SLUG not in gh.variables
    assert ["gh", "run", "rerun", "1", "--repo", SLUG] in gh.mutations
    assert len(alerts) == 1


def test_no_working_tier_alerts_once_a_day(tmp_path, alerts):
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    gh.controller_ready = 0
    fo.tick([SLUG], args(tmp_path), gh, NOW)
    fo.tick([SLUG], args(tmp_path), gh, NOW + timedelta(minutes=5))
    assert len(alerts) == 1
    fo.tick([SLUG], args(tmp_path), gh, NOW + timedelta(hours=25))
    assert len(alerts) == 2


def test_a_dry_run_sends_no_alert(tmp_path, alerts):
    gh = FakeGh(runs={SLUG: [run_row(7, "queued", 25)]})
    gh.controller_ready = 0
    fo.tick([SLUG], args(tmp_path, dry_run=True), gh, NOW)
    assert alerts == []
