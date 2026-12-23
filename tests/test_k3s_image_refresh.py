"""Tests for k3s_image_refresh: what is rebuilt, what is never promoted, and how a bad promotion is undone.

Podman, git, kubectl and the repositories' verify scripts are replaced by one recording runner, so nothing here
needs a cluster or builds an image.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import k3s_image_refresh as refresh  # noqa: E402

BUILD_SCRIPT = """#!/usr/bin/env bash
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
CREW_CHIEF="${CREW_CHIEF_DIR:-$REPO/../crew-chief}"
SHOCK="${SHOCK_RELAY_DIR:-$REPO/../shock-relay}"
IMAGE="localhost/app:k3s"
cp "$HERE/Containerfile" "$WORK/Containerfile"
podman build -t "$IMAGE" -f "$WORK/Containerfile" "$WORK"
"""


def done(stdout: str = "", code: int = 0, stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], code, stdout, stderr)


class World:
    """A fake registry, podman image store, cluster and repository hooks."""

    def __init__(self) -> None:
        self.base = ["base-2"]
        self.images = {"running": ["base-1", "app"], "candidate": ["base-2", "app2"]}
        self.local: dict[str, str] = {}
        self.registry = "running"
        self.os_updates = "apt openssl 3.5.4\n"
        self.pip: dict = {}
        self.check_fails = False
        self.build_fails = False
        self.probes = {
            "running": {"files": {"/app/a.py": "1"}, "checks": {"import app": True, "ffmpeg runs": True}},
            "candidate": {"files": {"/app/a.py": "1"}, "checks": {"import app": True, "ffmpeg runs": True}},
        }
        # results of verify.sh, in order of the calls; True passes
        self.verify: list[bool] = []
        self.verify_image = True
        self.calls: list[list[str]] = []
        self.pushed: list[tuple[str, str]] = []
        self.build_env: dict = {}
        self.left_after_build = ""  # OS packages the recipe leaves behind
        self.upgrade_layer = ""
        self.pip_after_build: dict = {}
        # commit -> (commit time, blob ids), newest first
        self.history = {"head999": (1_900_000_000, "2"), "abc123def4567890": (1_700_000_000, "1")}

    def resolve(self, ref: str) -> str:
        if ref.startswith(refresh.REGISTRY):
            return self.local.get(ref, self.registry)
        return self.local[ref]

    def run(self, command, *, env=None, timeout=600, cwd=None):
        self.calls.append(command)
        tool = command[0]
        if tool == "podman":
            return self.podman(command)
        if tool == "git":
            if "symbolic-ref" in command:
                return done("origin/main\n")
            if "log" in command:
                return done("".join(f"{sha} {stamp}\n" for sha, (stamp, _) in self.history.items()))
            if "rev-parse" in command:
                return done(next(iter(self.history)) + "\n")
            if "ls-tree" in command:
                return done(self.history[command[-1]][1] + "\n")
            if "clone" in command and "--shared" in command:
                k3s = Path(command[-1]) / "deploy" / "k3s"
                k3s.mkdir(parents=True)
                (k3s / "push-image.sh").write_text("real push\n")
            return done()
        if tool == "kubectl":
            if "get" in command:
                item = {
                    "metadata": {"namespace": "app", "name": "app-web"},
                    "spec": {"template": {"spec": {"containers": [{"image": "localhost:5000/app:k3s"}]}}},
                }
                return done(json.dumps({"items": [item]}))
            return done()
        script = Path(command[1]).name
        if script == "build-image.sh":
            self.build_env = dict(env)
            stub = Path(env["CREW_CHIEF_DIR"]) / "deploy" / "k3s" / "push-image.sh"
            assert "not pushed" in stub.read_text()
            assert "not pushed" in (Path(command[1]).parent / "push-image.sh").read_text()
            if self.build_fails:
                return done(code=1, stderr="no network")
            self.local["localhost/app:k3s"] = "candidate"
            return done()
        if script == "verify-image.sh":
            return done(code=0 if self.verify_image else 1, stdout="FAIL no GPU")
        if script == "verify.sh":
            passed = self.verify.pop(0) if self.verify else True
            return done(code=0 if passed else 1, stdout="" if passed else "FAIL probe")
        raise AssertionError(f"unexpected command {command}")

    def podman(self, command):
        verb = command[1]
        if verb == "build":
            self.upgrade_layer = (Path(command[-1]) / "Containerfile").read_text()
            self.left_after_build = ""
            self.pip_after_build = {
                python: {name: latest for name, latest in found.items() if name != "pip"}
                for python, found in self.pip_after_build.items()
            }
            return done()
        if verb == "pull":
            if command[-1].startswith(refresh.REGISTRY):
                self.local.pop(command[-1], None)
            return done()
        if verb == "image":
            ref = command[-1]
            if ref.startswith("docker.io/"):
                return done(json.dumps([{"RootFS": {"Layers": self.base}}]))
            which = self.resolve(ref)
            return done(json.dumps([{
                "Id": which, "Created": "2026-11-15T07:00:00Z", "RootFS": {"Layers": self.images[which]},
                "Config": {"Entrypoint": ["app"], "Cmd": ["web"]},
            }]))
        if verb == "tag":
            self.local[command[3]] = self.resolve(command[2])
            return done()
        if verb == "push":
            ref = command[-1]
            which = self.local[ref]
            self.pushed.append((ref.rsplit(":", 1)[1], which))
            if ref.endswith(":k3s"):
                self.registry = which
            return done()
        if verb == "run":
            ref = command[command.index("--entrypoint") + 2]
            script = command[command.index("-c") + 1]
            if script == refresh.PROBE:
                assert command[command.index("--network") + 1] == "none"
                return done(json.dumps(self.probes[self.resolve(ref)]))
            if self.check_fails:
                return done(code=100, stderr="Temporary failure resolving")
            current = self.resolve(ref) == "running"
            if script == refresh.OS_UPGRADES:
                return done((self.os_updates if current else self.left_after_build) + "checked\n")
            return done(json.dumps(self.pip if current else self.pip_after_build))
        raise AssertionError(f"unexpected podman {command}")


class RefreshCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "git"
        k3s = self.root / "util-repos" / "app" / "deploy" / "k3s"
        k3s.mkdir(parents=True)
        (k3s / "build-image.sh").write_text(BUILD_SCRIPT)
        (k3s / "Containerfile").write_text("FROM docker.io/library/python:3.12-slim\n")
        (k3s / "verify.sh").write_text("")
        self.k3s = k3s
        self.world = World()
        self.log: list[str] = []
        self.refresher = refresh.Refresher(
            Path(self._tmp.name) / "state", self.world.run, lambda _ref: True, self.log.append, lambda _seconds: None
        )

    def go(self, *, apply: bool = True, force: bool = False) -> refresh.Outcome:
        outcomes = self.refresher.refresh(refresh.discover(self.root), apply=apply, force=force)
        self.assertEqual(len(outcomes), 1)
        return outcomes[0]

    def live_pushes(self) -> list[str]:
        return [which for tag, which in self.world.pushed if tag == "k3s"]


class Discovery(RefreshCase):
    def test_the_build_script_names_the_image_its_containerfile_and_siblings(self) -> None:
        [image] = refresh.discover(self.root)
        self.assertEqual((image.name, image.tag), ("app", "k3s"))
        self.assertEqual(image.containerfile, self.k3s / "Containerfile")
        self.assertEqual(image.siblings, (("SHOCK_RELAY_DIR", "shock-relay"),))

    def test_a_custom_build_is_reported_and_left_alone(self) -> None:
        (self.k3s / "build-image.sh").write_text('IMAGE="localhost/app:k3s"\n"$REPO/scripts/build.sh"\n')
        self.assertEqual(self.go().status, "unmanaged")
        self.assertEqual(self.world.pushed, [])

    def test_the_final_stage_decides_the_base_image(self) -> None:
        path = self.k3s / "Containerfile"
        path.write_text("FROM docker.io/a:1 AS build\nFROM docker.io/b:2 AS run\nFROM run\n")
        self.assertEqual(refresh.base_reference(path), "docker.io/b:2")
        path.write_text("ARG BASE\nFROM ${BASE}\n")
        with self.assertRaises(refresh.RefreshError):
            refresh.base_reference(path)

    def test_an_image_that_is_not_deployed_is_not_built(self) -> None:
        self.refresher.has_image = lambda _ref: False
        self.assertEqual(self.refresher.refresh(refresh.discover(self.root), apply=True), [])
        self.assertEqual(self.world.calls, [])


class Roots(RefreshCase):
    def test_files_copied_outside_app_are_compared_too(self) -> None:
        path = self.k3s / "Containerfile"
        path.write_text(
            "FROM docker.io/a:1\nCOPY stage/src /opt/tool/src\nCOPY web ./web\nCOPY --from=build /x /usr/x\n"
        )
        self.assertEqual(refresh.application_roots(path), ["/app", "/opt/tool/src"])

    def test_an_image_with_no_application_files_cannot_be_checked(self) -> None:
        (self.k3s / "Containerfile").write_text("FROM docker.io/library/python:3.12-slim\nCOPY a.py /app/\n")
        self.world.probes["running"]["files"] = {}
        outcome = self.go()
        self.assertEqual(outcome.status, "failed")
        self.assertIn("no application files", outcome.detail)
        self.assertEqual(self.world.pushed, [])


class Checking(RefreshCase):
    def test_check_reports_and_changes_nothing(self) -> None:
        outcome = self.go(apply=False)
        self.assertEqual(outcome.status, "outdated")
        self.assertIn("base image moved", outcome.detail)
        self.assertIn("openssl", outcome.detail)
        self.assertEqual(self.world.pushed, [])
        self.assertFalse((self.refresher.state_dir / refresh.STATE_FILE).exists())
        self.assertFalse(any(c[0] in ("bash", "kubectl", "git") for c in self.world.calls))

    def test_a_current_image_is_left_alone(self) -> None:
        self.world.base, self.world.os_updates = ["base-1"], ""
        self.assertEqual(self.go().status, "current")
        self.assertEqual(self.world.pushed, [])

    def test_a_python_update_alone_triggers_a_rebuild(self) -> None:
        self.world.base, self.world.os_updates = ["base-1"], ""
        self.world.pip = {"/opt/v/bin/python": {"torch": "9.0"}}
        outcome = self.go(apply=False)
        self.assertEqual(outcome.status, "outdated")
        self.assertIn("torch", outcome.detail)

    def test_a_check_that_cannot_run_is_an_error_not_up_to_date(self) -> None:
        self.world.check_fails = True
        self.assertEqual(self.go().status, "error")
        self.assertEqual(self.world.pushed, [])

    def test_what_a_rebuild_cannot_update_does_not_rebuild_again(self) -> None:
        self.world.pip = self.world.pip_after_build = {"/usr/bin/python3": {"pinned": "2"}}
        self.assertEqual(self.go().status, "refreshed")
        self.world.base = ["base-2"]
        self.assertEqual(self.go().status, "current")
        self.assertEqual(self.go(apply=False, force=True).status, "outdated")


class Promotion(RefreshCase):
    def test_a_good_candidate_is_promoted_restarted_and_verified(self) -> None:
        outcome = self.go()
        self.assertEqual(outcome.status, "refreshed", outcome.detail)
        self.assertEqual(self.live_pushes(), ["candidate"])
        verbs = [c[4] for c in self.world.calls if c[0] == "kubectl" and "rollout" in c]
        self.assertEqual(verbs, ["restart", "status"])
        record = self.refresher.load_state()["app"]
        self.assertEqual(record["built"], {**record["built"], "id": "candidate", "revision": "abc123def4567890"})

    def test_the_build_uses_no_layer_cache_and_never_allows_uncommitted_source(self) -> None:
        self.go()
        self.assertEqual(self.world.build_env["BUILDAH_LAYERS"], "false")
        self.assertEqual(self.world.build_env["ALLOW_DIRTY"], "")
        self.assertIn("SHOCK_RELAY_DIR", self.world.build_env)

    def test_the_commit_holding_the_running_files_is_built_with_the_current_recipe(self) -> None:
        self.go()
        checkouts = [c[c.index("checkout") :] for c in self.world.calls if c[0] == "git" and "checkout" in c]
        self.assertIn(["checkout", "-q", "--detach", "abc123def4567890"], checkouts)
        self.assertIn(["checkout", "-q", "head999", "--", "deploy/k3s"], checkouts)

    def test_an_image_no_commit_explains_is_not_rebuilt(self) -> None:
        self.world.history = {"head999": (1_900_000_000, "other")}
        outcome = self.go()
        self.assertEqual(outcome.status, "failed")
        self.assertIn("holds any of the running image's files", outcome.detail)
        self.assertEqual(self.world.pushed, [])

    def test_os_packages_the_recipe_leaves_behind_are_upgraded_in_one_more_layer(self) -> None:
        self.world.left_after_build = "apt libzstd1 1.5.8\n"
        self.assertEqual(self.go().status, "refreshed")
        self.assertIn("apt-get -y upgrade", self.world.upgrade_layer)
        self.assertIn("FROM localhost/app:k3s", self.world.upgrade_layer)
        self.assertTrue(self.world.upgrade_layer.endswith("USER 0\n"))

    def test_pip_itself_is_upgraded_in_each_interpreter_where_it_is_behind(self) -> None:
        self.world.pip = self.world.pip_after_build = {
            "/usr/local/bin/python3": {"pip": "26.3"},
            "/opt/v/bin/python": {"pip": "26.3", "pinned": "2"},
        }
        self.assertEqual(self.go().status, "refreshed")
        layer = self.world.upgrade_layer
        for python in ("/usr/local/bin/python3", "/opt/v/bin/python"):
            self.assertIn(f"{python} -m pip install --no-cache-dir --disable-pip-version-check pip==26.3", layer)
        self.assertNotIn("pinned", layer)
        self.assertNotIn("apt-get", layer)

    def test_a_current_candidate_gets_no_extra_layer(self) -> None:
        self.go()
        self.assertEqual(self.world.upgrade_layer, "")

    def test_changed_application_code_is_held(self) -> None:
        self.world.probes["candidate"]["files"] = {"/app/a.py": "2"}
        outcome = self.go()
        self.assertEqual(outcome.status, "held")
        self.assertIn("/app/a.py", outcome.detail)
        self.assertEqual(self.live_pushes(), [])
        self.assertEqual(self.world.local["localhost/app:k3s"], "running")

    def test_a_candidate_that_lost_something_is_not_promoted(self) -> None:
        self.world.probes["candidate"]["checks"] = {"import app": True, "ffmpeg runs": False}
        outcome = self.go()
        self.assertEqual(outcome.status, "failed")
        self.assertIn("ffmpeg runs", outcome.detail)
        self.assertEqual(self.live_pushes(), [])

    def test_a_failed_build_promotes_nothing(self) -> None:
        self.world.build_fails = True
        self.assertEqual(self.go().status, "failed")
        self.assertEqual(self.world.pushed, [])

    def test_a_deployment_that_does_not_verify_now_is_left_alone(self) -> None:
        self.world.verify = [False]
        outcome = self.go()
        self.assertEqual(outcome.status, "held")
        self.assertFalse(any("build-image.sh" in " ".join(c) for c in self.world.calls))

    def test_the_repository_candidate_check_runs_before_promotion(self) -> None:
        (self.k3s / "verify-image.sh").write_text("")
        self.world.verify_image = False
        outcome = self.go()
        self.assertEqual(outcome.status, "failed")
        self.assertEqual(self.world.pushed, [("candidate", "candidate")])
        self.assertEqual(self.world.registry, "running")

    def test_a_failed_verify_after_promotion_puts_the_previous_image_back(self) -> None:
        self.world.verify = [True, *[False] * refresh.VERIFY_ATTEMPTS, True]
        outcome = self.go()
        self.assertEqual(outcome.status, "rolled-back", outcome.detail)
        self.assertEqual(self.live_pushes(), ["candidate", "running"])
        self.assertEqual(self.world.registry, "running")
        self.assertEqual(self.world.local["localhost/app:k3s"], "running")
        restarts = [c for c in self.world.calls if c[0] == "kubectl" and "restart" in c]
        self.assertEqual(len(restarts), 2)

    def test_a_slow_first_answer_after_the_rollout_is_not_rolled_back(self) -> None:
        self.world.verify = [True, False, True]
        outcome = self.go()
        self.assertEqual(outcome.status, "refreshed", outcome.detail)
        self.assertEqual(self.live_pushes(), ["candidate"])

    def test_a_rollback_that_fails_says_so(self) -> None:
        self.world.verify = [True, *[False] * refresh.VERIFY_ATTEMPTS]
        real = self.world.run

        def run(command, **kwargs):
            if command[:2] == ["podman", "push"] and self.world.registry == "candidate":
                return done(code=1, stderr="registry gone")
            return real(command, **kwargs)

        self.refresher.run = run
        outcome = self.go()
        self.assertEqual(outcome.status, "failed")
        self.assertIn("ROLLBACK FAILED", outcome.detail)

    def test_a_failed_candidate_is_not_rebuilt_until_something_changes_or_forced(self) -> None:
        self.world.build_fails = True
        self.assertEqual(self.go().status, "failed")
        self.assertEqual(self.go().status, "skipped")
        self.assertEqual(self.go(force=True).status, "failed")
        self.world.os_updates = "apt openssl 3.5.5\n"
        self.assertEqual(self.go().status, "failed")


class ToolImages(RefreshCase):
    """An image that only installs packages, such as a CI runner: there is no application code to compare."""

    def setUp(self) -> None:
        super().setUp()
        (self.k3s / "build-image.sh").write_text("".join(
            line for line in BUILD_SCRIPT.splitlines(keepends=True) if not line.startswith("SHOCK=")
        ))

    def test_it_is_rebuilt_from_the_current_recipe(self) -> None:
        for probe in self.world.probes.values():
            probe["files"] = {}
        outcome = self.go()
        self.assertEqual(outcome.status, "refreshed", outcome.detail)
        self.assertEqual(self.live_pushes(), ["candidate"])
        self.assertEqual(self.refresher.load_state()["app"]["built"]["revision"], "head999")


class RunnerImage(unittest.TestCase):
    """This repository's own recipe, as the refresh discovers it."""

    ROOT = Path(__file__).resolve().parent.parent

    def test_the_refresh_can_manage_it(self) -> None:
        image = refresh.parse_build_script(self.ROOT / "deploy" / "k3s" / "build-image.sh")
        self.assertEqual(image.name, "arc-runner")
        self.assertTrue(image.containerfile.is_file())
        self.assertFalse(refresh.copies_application(image.containerfile))
        self.assertEqual(refresh.base_reference(image.containerfile), f"ghcr.io/actions/actions-runner:{image.tag}")
        for script in ("build-image.sh", "verify.sh", "verify-image.sh"):
            self.assertTrue(os.access(self.ROOT / "deploy" / "k3s" / script, os.X_OK), script)

    def test_every_file_that_names_the_version_agrees(self) -> None:
        tag = refresh.parse_build_script(self.ROOT / "deploy" / "k3s" / "build-image.sh").tag
        for relative in ("deploy/k3s/verify-image.sh", "config/github-runners/k3s/scale-set-values.yaml.template"):
            self.assertIn(f"localhost:5000/arc-runner:{tag}", (self.ROOT / relative).read_text(), relative)


class VerifyImage(unittest.TestCase):
    """verify-image.sh against a stand-in kubectl."""

    SCRIPT = Path(__file__).resolve().parent.parent / "deploy" / "k3s" / "verify-image.sh"

    def run_check(self, phase: str, log: str) -> tuple[subprocess.CompletedProcess, str]:
        with tempfile.TemporaryDirectory() as tmp:
            stub, seen = Path(tmp) / "kubectl", Path(tmp) / "manifest"
            stub.write_text(
                f'#!/bin/sh\ncase "$*" in *apply*) cat >"{seen}";; *"get pod"*) printf %s "{phase}";; '
                f'*logs*) printf "%s\\n" "{log}";; esac\n'
            )
            stub.chmod(0o755)
            finished = subprocess.run(
                ["bash", str(self.SCRIPT), "localhost:5000/arc-runner:candidate"], capture_output=True, text=True,
                env={**os.environ, "KUBECTL": str(stub), "POLL_SECONDS": "0"}, check=False, timeout=60,
            )
            return finished, seen.read_text()

    def test_it_always_pulls_and_passes_only_on_a_complete_run(self) -> None:
        finished, manifest = self.run_check("Succeeded", "image-check-passed")
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertIn("imagePullPolicy: Always", manifest)
        self.assertIn("image: localhost:5000/arc-runner:candidate", manifest)
        for phase, log in (("Failed", "age: not found"), ("Succeeded", "cut short"), ("Pending", "")):
            self.assertEqual(self.run_check(phase, log)[0].returncode, 1, phase)


class Alerts(RefreshCase):
    ENV = {"JOB_GUARD_NOTIFY_SIGNAL_TARGET": "+10000000000"}

    def test_a_problem_is_sent_once_and_success_never(self) -> None:
        sent: list[str] = []

        def sender(_root, _route, _subject, body):
            sent.append(body)

        failed = refresh.Outcome("app", "failed", "build broke", "plan1")
        for _ in range(2):
            refresh.send_alerts(self.refresher, [failed], self.ENV, sender)
        self.assertEqual(len(sent), 1)
        refresh.send_alerts(self.refresher, [refresh.Outcome("app", "refreshed")], self.ENV, sender)
        self.assertEqual(len(sent), 1)
        refresh.send_alerts(self.refresher, [failed], self.ENV, sender)
        self.assertEqual(len(sent), 2)

    def test_an_undelivered_alert_is_retried(self) -> None:
        attempts: list[int] = []

        def sender(*_args):
            attempts.append(1)
            return "offline"

        failed = refresh.Outcome("app", "failed", "x", "p")
        refresh.send_alerts(self.refresher, [failed], self.ENV, sender)
        refresh.send_alerts(self.refresher, [failed], self.ENV, sender)
        self.assertEqual(len(attempts), 2)

    def test_its_own_targets_win_over_the_job_guards(self) -> None:
        routes = refresh.alert_routes({**self.ENV, "K3S_IMAGE_NOTIFY_GMAIL_TARGET": "owner@example.com"})
        self.assertEqual([r.service for r in routes], ["gmail"])


class Scripts(unittest.TestCase):
    def test_pip_check_skips_an_interpreter_without_pip(self) -> None:
        output = io.StringIO()
        missing = subprocess.CompletedProcess([], 1, "", "No module named pip")
        with mock.patch("subprocess.run", return_value=missing), mock.patch("sys.stdout", output):
            exec(compile(refresh.PIP_OUTDATED, "pip", "exec"), {})
        self.assertEqual(json.loads(output.getvalue()), {})

    def test_a_base_image_may_take_its_version_from_an_argument(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            recipe = Path(tmp) / "Containerfile"
            recipe.write_text("ARG V=1.2\nFROM ghcr.io/x/runner:${V}\n")
            self.assertEqual(refresh.base_reference(recipe), "ghcr.io/x/runner:1.2")
            recipe.write_text("ARG V\nFROM ghcr.io/x/runner:${V}\n")
            with self.assertRaises(refresh.RefreshError):
                refresh.base_reference(recipe)

    def test_results_reach_a_pipe_as_they_happen(self) -> None:
        stream = io.TextIOWrapper(io.BytesIO())
        with tempfile.TemporaryDirectory() as root, mock.patch("sys.stdout", stream), mock.patch.object(
            refresh.Refresher, "unmanaged", return_value=[]
        ):
            self.assertEqual(refresh.main(["check", "--root", root, "--state-dir", root]), 0)
        self.assertTrue(stream.line_buffering)

    def test_commands_do_not_inherit_the_repository_a_git_hook_points_at(self) -> None:
        with mock.patch.dict("os.environ", {"GIT_DIR": "/nonexistent", "GIT_INDEX_FILE": "/nonexistent/index"}):
            done = refresh.run_command(["sh", "-c", 'printf %s "${GIT_DIR-}${GIT_INDEX_FILE-}"'])
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_image_times_with_nanoseconds_parse(self) -> None:
        self.assertEqual(refresh.parse_time("2026-11-15T07:00:00.123456789Z"), refresh.parse_time("2026-11-15T07:00:00Z"))

    def test_the_programs_run_inside_images_are_valid_python_and_shell(self) -> None:
        compile(refresh.PROBE, "probe", "exec")
        compile(refresh.PIP_OUTDATED, "pip", "exec")
        upgrade = refresh.PIP_SELF_UPGRADE.format(python=sys.executable, version="0")
        parsed = subprocess.run(["sh", "-n", "-c", upgrade], capture_output=True, check=False)
        self.assertEqual(parsed.returncode, 0, parsed.stderr)
        compile(upgrade.split(' -c "', 1)[1].split('"; then', 1)[0], "managed", "exec")
        checked = subprocess.run(["sh", "-n", "-c", refresh.OS_UPGRADES], capture_output=True, check=False)
        self.assertEqual(checked.returncode, 0, checked.stderr)


if __name__ == "__main__":
    unittest.main()
