"""Tests for job_guard: when a job may start, and what the installer writes."""

from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import job_guard as guard  # noqa: E402

COOL = guard.Readings(load_per_core=0.10, cpu_temp_c=45.0, gpu_temp_c=40.0)
LIMITS = guard.Limits()
HEAVY = guard.UnitPolicy("heavy", "3h")
LIGHT = guard.UnitPolicy("light", "15min")
EXEMPT = guard.UnitPolicy("exempt", None)


class CheckoutPriorityTests(unittest.TestCase):
    def test_bug_sweep_uses_its_own_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            guard.os.environ, {"AGENTIC_STATE_DIR": tmp}
        ):
            root = Path(tmp)
            (root / "bug_sweep_agentic.tsv").write_text("1\tdeferred\tbusy\n" * 3)
            self.assertEqual(guard.priority(guard.read_state(root, "bug-sweep-agentic.service")), 3)
            self.assertEqual(guard.priority(guard.read_state(root, "template-consolidation-agentic.service")), 0)

    def test_busy_runs_age_across_admissions_until_review_finishes(self) -> None:
        unit = "template-consolidation-agentic.service"
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            guard.os.environ, {"AGENTIC_STATE_DIR": tmp}
        ):
            root = Path(tmp)
            history = root / "template_consolidation_agentic.tsv"
            history.write_text("0\tdone\t\n")
            for count in range(1, 5):
                with history.open("a") as out:
                    out.write(f"{count}\tdeferred\tbusy\n")
                guard.write_state(root, unit, None)
                self.assertEqual(guard.priority(guard.read_state(root, unit)), count)
            guard.write_state(root, unit, {"carried": 2})
            state = guard.read_state(root, unit)
            self.assertEqual(guard.priority(state), 6)
            self.assertEqual(guard.guard_deferrals(state), 2)
            self.assertTrue(guard.has_priority(state, LIMITS, budgeted=True))
            self.assertEqual(guard.priority(guard.read_state(root, "other.service")), 0)
            with history.open("a") as out:
                out.write("5\tdone\t\n")
            self.assertEqual(guard.priority(guard.read_state(root, unit)), 2)


class DecideTests(unittest.TestCase):
    def test_heavy_job_runs_on_a_cool_idle_machine(self) -> None:
        self.assertEqual(guard.decide(HEAVY, COOL, LIMITS)[0], True)

    def test_heavy_job_waits_for_each_kind_of_pressure(self) -> None:
        cases = {
            "hot cpu": guard.Readings(0.1, 82.0, 40.0),
            "hot gpu": guard.Readings(0.1, 45.0, 85.0),
            "busy": guard.Readings(0.95, 45.0, 40.0),
            "critical cpu": guard.Readings(0.1, 98.0, 40.0),
        }
        for label, readings in cases.items():
            with self.subTest(label):
                run, reason = guard.decide(HEAVY, readings, LIMITS)
                self.assertFalse(run, reason)

    def test_heavy_job_waits_for_an_earlier_heavy_peer(self) -> None:
        run, reason = guard.decide(
            HEAVY, COOL, LIMITS, earlier_heavy_peers=["render.service"]
        )
        self.assertFalse(run)
        self.assertIn("render.service", reason)

    def test_light_job_ignores_everything_but_the_critical_temperature(self) -> None:
        busy_and_hot = guard.Readings(2.0, 85.0, 90.0)
        self.assertTrue(
            guard.decide(LIGHT, busy_and_hot, LIMITS, earlier_heavy_peers=["x"])[0]
        )
        self.assertFalse(
            guard.decide(LIGHT, guard.Readings(0.1, 91.0, None), LIMITS)[0]
        )

    def test_exempt_job_is_never_held(self) -> None:
        self.assertTrue(
            guard.decide(EXEMPT, guard.Readings(9.0, 99.0, 99.0), LIMITS)[0]
        )

    def test_unreadable_sensors_never_block_a_job(self) -> None:
        self.assertTrue(
            guard.decide(HEAVY, guard.Readings(None, None, None), LIMITS)[0]
        )


class PeerOrderTests(unittest.TestCase):
    def test_exactly_one_of_two_simultaneous_jobs_proceeds(self) -> None:
        peers = [guard.Peer("a.service", 100), guard.Peer("b.service", 100)]
        self.assertEqual(guard.peers_to_wait_for("a.service", 100, peers), [])
        self.assertEqual(
            guard.peers_to_wait_for("b.service", 100, peers), ["a.service"]
        )

    def test_later_job_yields_to_the_one_already_running(self) -> None:
        peers = [guard.Peer("old.service", 50), guard.Peer("new.service", 900)]
        self.assertEqual(
            guard.peers_to_wait_for("new.service", 900, peers), ["old.service"]
        )
        self.assertEqual(guard.peers_to_wait_for("old.service", 50, peers), [])


class TempDirCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.state = self.root / "state"
        self.addCleanup(self._tmp.cleanup)


class CheckCase(TempDirCase):
    def run_check(
        self,
        readings,
        *,
        active=None,
        config=None,
        unit="job.service",
        budgeted=False,
        now=1000.0,
    ):
        retries: list[tuple[str, int]] = []

        def retry(name: str, minutes: int) -> bool:
            retries.append((name, minutes))
            return True

        code, message = guard.check(
            unit,
            config or guard.Config(),
            self.state,
            readings=readings,
            active=active if active is not None else {unit: 10},
            retry=retry,
            now=now,
            rng=random.Random(0),
            budgeted=budgeted,
        )
        return code, message, retries


class CheckTests(CheckCase):
    def test_deferral_schedules_a_retry_and_counts(self) -> None:
        hot = guard.Readings(0.1, 85.0, None)
        code, message, retries = self.run_check(hot)
        self.assertEqual(code, guard.DEFER)
        self.assertEqual(retries[0][0], "job.service")
        self.assertGreaterEqual(retries[0][1], LIMITS.retry_minutes)
        self.assertLessEqual(
            retries[0][1], LIMITS.retry_minutes + LIMITS.retry_jitter_minutes
        )
        self.assertEqual(guard.read_state(self.state, "job.service")["deferrals"], 1)
        self.assertIn("deferred 1/6", message)

        self.run_check(hot)
        state = guard.read_state(self.state, "job.service")
        self.assertEqual(state["deferrals"], 2)
        self.assertEqual(state["first_deferred_at"], 1000.0)

    def test_running_clears_the_deferral_count(self) -> None:
        self.run_check(guard.Readings(0.1, 85.0, None))
        code, _, retries = self.run_check(COOL)
        self.assertEqual(code, guard.RUN)
        self.assertEqual(retries, [])
        self.assertEqual(guard.read_state(self.state, "job.service"), {})

    def test_gives_up_after_the_deferral_cap_without_another_retry(self) -> None:
        hot = guard.Readings(0.1, 85.0, None)
        for _ in range(LIMITS.max_deferrals):
            self.run_check(hot)
        code, message, retries = self.run_check(hot)
        self.assertEqual(code, guard.DEFER)
        self.assertEqual(retries, [])
        self.assertIn("next scheduled run", message)
        state = guard.read_state(self.state, "job.service")
        self.assertEqual(state["carried"], LIMITS.max_deferrals)
        self.assertEqual(state["cooldown_minutes"], LIMITS.drop_cooldown_minutes)
        self.assertEqual(state["cooldown_until"], 1000.0 + 20 * 60)
        events = [
            json.loads(x)
            for x in (self.state / "events.jsonl").read_text().splitlines()
        ]
        self.assertEqual(
            [(e["kind"], e["unit"]) for e in events], [("dropped", "job.service")]
        )

    def test_retries_wait_longer_each_time_up_to_the_cap(self) -> None:
        hot = guard.Readings(0.1, 85.0, None)
        waits = [self.run_check(hot)[2][-1][1] for _ in range(LIMITS.max_deferrals)]
        first = waits[:3]  # later ones are held retries, which stay short
        self.assertEqual(first, sorted(first))
        self.assertGreater(first[1], first[0] * 1.5)
        self.assertLessEqual(max(waits), LIMITS.retry_max_minutes)

    def test_a_dropped_job_stays_quiet_until_its_cooldown_ends(self) -> None:
        hot = guard.Readings(0.1, 85.0, None)
        for _ in range(LIMITS.max_deferrals + 1):
            self.run_check(hot)
        events = (self.state / "events.jsonl").read_text().count("dropped")
        code, message, retries = self.run_check(hot, now=1000.0 + 60)
        self.assertEqual(code, guard.DEFER)
        self.assertEqual(retries, [])
        self.assertIn("cooling down", message)
        self.assertEqual((self.state / "events.jsonl").read_text().count("dropped"), events)
        # An idle machine still starts it, and that resets the backoff.
        code, _, _ = self.run_check(COOL, now=1000.0 + 120)
        self.assertEqual(code, guard.RUN)
        self.assertEqual(guard.read_state(self.state, "job.service"), {})

    def test_consecutive_drops_double_the_cooldown(self) -> None:
        hot = guard.Readings(0.1, 85.0, None)
        for _ in range(LIMITS.max_deferrals + 1):
            self.run_check(hot)
        later = 1000.0 + 3600
        for _ in range(LIMITS.max_deferrals + 1):
            self.run_check(hot, now=later)
        state = guard.read_state(self.state, "job.service")
        self.assertEqual(state["cooldown_minutes"], 2 * LIMITS.drop_cooldown_minutes)

    def test_heavy_job_defers_to_a_recorded_heavy_peer_but_not_a_light_one(
        self,
    ) -> None:
        self.state.mkdir()
        (self.state / "guarded-units.json").write_text(
            '{"job.service": "heavy", "render.service": "heavy", "poll.service": "light"}'
        )
        active = {"job.service": 500, "render.service": 100, "poll.service": 50}
        code, message, _ = self.run_check(COOL, active=active)
        self.assertEqual(code, guard.DEFER)
        self.assertIn("render.service", message)
        self.assertNotIn("poll.service", message)

        code, _, _ = self.run_check(
            COOL, active={"job.service": 500, "poll.service": 50}
        )
        self.assertEqual(code, guard.RUN)


class PriorityTests(CheckCase):
    """A job that keeps waiting stops yielding to other heavy jobs."""

    def setUp(self) -> None:
        super().setUp()
        self.state.mkdir(parents=True)
        (self.state / "guarded-units.json").write_text(
            json.dumps({"job.service": "heavy", "long.service": "heavy"})
        )
        self.busy = {"long.service": 1, "job.service": 10}

    def test_a_job_deferred_twice_passes_to_the_budget(self) -> None:
        for _ in range(2):
            code, message, _ = self.run_check(COOL, active=self.busy, budgeted=True)
            self.assertEqual(code, guard.DEFER, message)
        code, message, retries = self.run_check(COOL, active=self.busy, budgeted=True)
        self.assertEqual(code, guard.RUN, message)
        self.assertIn("deferred 2x", message)
        self.assertIn("long.service", message)
        self.assertEqual(retries, [])
        self.assertEqual(guard.read_state(self.state, "job.service"), {})

    def test_without_a_budget_heavy_jobs_stay_one_at_a_time(self) -> None:
        for _ in range(4):
            code, message, _ = self.run_check(COOL, active=self.busy)
            self.assertEqual(code, guard.DEFER, message)

    def test_priority_never_overrides_heat(self) -> None:
        guard.write_state(self.state, "job.service", {"deferrals": 5})
        hot = guard.Readings(0.1, 85.0, None)
        code, message, _ = self.run_check(hot, active=self.busy, budgeted=True)
        self.assertEqual(code, guard.DEFER, message)

    def test_a_dropped_trigger_keeps_its_priority(self) -> None:
        hot = guard.Readings(0.1, 85.0, None)
        for _ in range(LIMITS.max_deferrals + 1):
            self.run_check(hot, active=self.busy, budgeted=True)
        state = guard.read_state(self.state, "job.service")
        self.assertEqual(state["carried"], LIMITS.max_deferrals)

        self.run_check(hot, active=self.busy, budgeted=True, now=1000.0 + 3600 * 24)
        state = guard.read_state(self.state, "job.service")
        self.assertEqual(
            (state["deferrals"], state["carried"]), (1, LIMITS.max_deferrals)
        )
        self.assertEqual(guard.priority(state), LIMITS.max_deferrals + 1)

        code, message, _ = self.run_check(COOL, active=self.busy, budgeted=True)
        self.assertEqual(code, guard.RUN, message)
        self.assertEqual(guard.read_state(self.state, "job.service"), {})

    def test_the_budget_is_detected_from_the_drop_ins(self) -> None:
        units = self.root / "units"
        dropins = units / "job.service.d"
        dropins.mkdir(parents=True)
        (dropins / "50-portfolio-job-guard.conf").write_text(
            "[Service]\nExecCondition=/usr/bin/python3 job_guard.py check --unit %n\n"
        )
        self.assertFalse(guard.followed_by_ecu(units, "job.service"))
        (dropins / "60-resource-arbiter.conf").write_text(
            "[Service]\nExecCondition=/usr/bin/python3 -m central_ecu check --unit %n\n"
        )
        self.assertTrue(guard.followed_by_ecu(units, "job.service"))


class HoldTests(CheckCase):
    """A job delayed long enough goes ahead of heavy jobs that have not started."""

    def setUp(self) -> None:
        super().setUp()
        self.state.mkdir(parents=True)
        (self.state / "guarded-units.json").write_text(
            json.dumps(
                {
                    "job.service": "heavy",
                    "old.service": "heavy",
                    "poll.service": "light",
                }
            )
        )

    def waiting(self, unit: str, deferrals: int, **extra) -> None:
        state = {"deferrals": deferrals, "first_deferred_at": 500.0, "retry_at": 1500.0}
        guard.write_state(self.state, unit, {**state, **extra})

    def test_a_long_delayed_job_holds_back_fresh_and_less_delayed_jobs(self) -> None:
        self.waiting("old.service", LIMITS.hold_others_after_deferrals)
        for mine in (None, {"deferrals": LIMITS.priority_after_deferrals}):
            guard.write_state(self.state, "job.service", mine)
            code, message, _ = self.run_check(COOL, budgeted=True)
            self.assertEqual(code, guard.DEFER, message)
            self.assertIn("longer-delayed job: old.service", message)

    def test_a_shorter_delay_holds_nothing_back(self) -> None:
        self.waiting("old.service", LIMITS.hold_others_after_deferrals - 1)
        code, message, _ = self.run_check(COOL)
        self.assertEqual(code, guard.RUN, message)

    def test_light_jobs_are_never_held(self) -> None:
        self.waiting("old.service", LIMITS.hold_others_after_deferrals)
        light = guard.Config(units={"poll": LIGHT})
        code, message, _ = self.run_check(COOL, config=light, unit="poll.service")
        self.assertEqual(code, guard.RUN, message)

    def test_a_dropped_or_lost_retry_holds_nothing_back(self) -> None:
        stale = 1000.0 - guard.HOLD_GRACE_SECONDS - 1
        for state in (
            {"carried": 9},
            {"deferrals": 5, "retry_at": stale},
            {"deferrals": 5},
        ):
            with self.subTest(state=state):
                guard.write_state(self.state, "old.service", state)
                code, message, _ = self.run_check(COOL)
                self.assertEqual(code, guard.RUN, message)

    def test_two_delayed_jobs_never_hold_each_other(self) -> None:
        heavy = ["job.service", "old.service"]
        self.waiting("old.service", 5)
        self.waiting("job.service", 5, first_deferred_at=900.0)
        ahead = {
            u: guard.holding_jobs(u, heavy, self.state, LIMITS, 1000.0) for u in heavy
        }
        self.assertEqual(ahead, {"job.service": ["old.service"], "old.service": []})

        self.waiting("job.service", 6, first_deferred_at=900.0)
        ahead = {
            u: guard.holding_jobs(u, heavy, self.state, LIMITS, 1000.0) for u in heavy
        }
        self.assertEqual(ahead, {"job.service": [], "old.service": ["job.service"]})

    def test_a_holding_job_retries_sooner_and_records_when(self) -> None:
        hot = guard.Readings(0.1, 85.0, None)
        guard.write_state(
            self.state,
            "job.service",
            {"deferrals": LIMITS.hold_others_after_deferrals - 1},
        )
        _, _, retries = self.run_check(hot)
        self.assertEqual(retries, [("job.service", LIMITS.held_retry_minutes)])
        state = guard.read_state(self.state, "job.service")
        self.assertEqual(state["retry_at"], 1000.0 + LIMITS.held_retry_minutes * 60)

        code, message, _ = self.run_check(COOL)
        self.assertEqual(code, guard.RUN, message)
        self.assertEqual(guard.read_state(self.state, "job.service"), {})


class ConfigTests(TempDirCase):
    def write(self, body: str) -> Path:
        path = self.root / "config.toml"
        path.write_text(body, encoding="utf-8")
        return path

    def test_missing_file_means_defaults(self) -> None:
        config = guard.load_config(self.root / "absent.toml")
        self.assertEqual(
            config.policy("anything.service"), guard.UnitPolicy("heavy", "3h")
        )

    def test_example_config_loads_and_overrides_per_unit(self) -> None:
        example = (
            Path(__file__).resolve().parents[1] / "config/job-guard/config.example.toml"
        )
        config = guard.load_config(example)
        self.assertEqual(config.limits, guard.Limits())
        self.assertEqual(config.policy("example-mail-poller.service"), LIGHT)
        self.assertEqual(config.policy("unlisted.service").job_class, "heavy")

    def test_bad_configs_are_rejected(self) -> None:
        bodies = (
            '[defaults]\nclass = "urgent"\n',
            '[defaults]\ntimeout = "soon"\n',
            "[limits]\ncpu_temp_hot_c = -5\n",
            "[limits]\nmade_up = 1\n",
            "[limits]\ncpu_temp_hot_c = 95\ncpu_temp_critical_c = 90\n",
            "not toml = = =\n",
        )
        for body in bodies:
            with self.subTest(body=body), self.assertRaises(guard.GuardError):
                guard.load_config(self.write(body))

    def test_check_fails_open_on_a_broken_config(self) -> None:
        code = guard.main(
            [
                "--config",
                str(self.write("[limits]\nmade_up = 1\n")),
                "--state-dir",
                str(self.state),
                "check",
                "--unit",
                "job.service",
            ]
        )
        self.assertEqual(code, guard.RUN)


class InstallTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.units = self.root / "units"
        self.units.mkdir()
        self.script = Path("/opt/portfolio/scripts/job_guard.py")

    def unit(
        self, name: str, body: str = "[Service]\nType=oneshot\nExecStart=/bin/true\n"
    ) -> None:
        (self.units / name).write_text(body, encoding="utf-8")

    def install(self, config=None, **kwargs):
        options = {"remove": False, "dry_run": False} | kwargs
        return guard.install(
            self.units, config or guard.Config(), self.state, self.script, **options
        )

    def test_only_timer_driven_services_get_a_dropin(self) -> None:
        self.unit("nightly.service")
        self.unit("nightly.timer", "[Timer]\nOnCalendar=daily\n")
        self.unit("daemon.service")
        self.unit("renamed.timer", "[Timer]\nUnit=other.service\n")
        self.unit("other.service")
        self.unit("orphan.timer", "[Timer]\nOnCalendar=daily\n")

        self.install()

        dropins = sorted(
            p.parent.name for p in self.units.glob(f"*.d/{guard.DROPIN_NAME}")
        )
        self.assertEqual(dropins, ["nightly.service.d", "other.service.d"])
        body = (self.units / "nightly.service.d" / guard.DROPIN_NAME).read_text()
        self.assertIn(
            f"ExecCondition=/usr/bin/python3 {self.script} check --unit %n", body
        )
        self.assertIn("TimeoutStartSec=3h", body)
        self.assertNotIn("RuntimeMaxSec", body)
        recorded = guard.guarded_units(self.state)
        self.assertEqual(
            recorded, {"nightly.service": "heavy", "other.service": "heavy"}
        )

    def test_the_time_limit_key_matches_the_service_type(self) -> None:
        # systemd ignores RuntimeMaxSec on a oneshot unit and logs a warning on
        # every reload; a long-running type ignores TimeoutStartSec once started.
        self.unit("batch.service")  # Type=oneshot
        self.unit("batch.timer", "[Timer]\nOnCalendar=daily\n")
        self.unit("worker.service", "[Service]\nExecStart=/bin/true\n")  # default type
        self.unit("worker.timer", "[Timer]\nOnCalendar=daily\n")
        self.unit("inst@.service", "[Service]\nType=oneshot\nExecStart=/bin/true\n")
        self.unit("inst@a.timer", "[Timer]\nOnCalendar=daily\n")

        self.install()

        def body(name: str) -> str:
            return (self.units / f"{name}.d" / guard.DROPIN_NAME).read_text()

        self.assertIn("TimeoutStartSec=3h", body("batch.service"))
        self.assertNotIn("RuntimeMaxSec", body("batch.service"))
        self.assertIn("RuntimeMaxSec=3h", body("worker.service"))
        self.assertNotIn("TimeoutStartSec", body("worker.service"))
        self.assertIn("TimeoutStartSec=3h", body("inst@a.service"))
        self.assertNotIn("RuntimeMaxSec", body("inst@a.service"))

    def test_a_unit_that_sets_its_own_limit_keeps_it(self) -> None:
        self.unit("slow.service", "[Service]\nType=oneshot\nTimeoutStartSec=7200\n")
        self.unit("slow.timer", "[Timer]\nOnCalendar=weekly\n")

        report = self.install()

        body = (self.units / "slow.service.d" / guard.DROPIN_NAME).read_text()
        self.assertIn("ExecCondition=", body)
        self.assertNotIn("TimeoutStartSec", body)
        self.assertIn("own limit kept", report[0])

    def test_a_unit_that_already_carries_the_check_is_not_checked_twice(self) -> None:
        # clockwork renders `start_condition` into the unit itself.
        self.unit(
            "native.service",
            "[Service]\nType=oneshot\n"
            f"ExecCondition=/usr/bin/python3 {self.script} check --unit %n\n"
            "ExecStart=/bin/true\n",
        )
        self.unit("native.timer", "[Timer]\nOnCalendar=daily\n")
        self.unit(
            "other.service",
            "[Service]\nType=oneshot\nExecCondition=/usr/bin/test -f /ready\nExecStart=/bin/true\n",
        )
        self.unit("other.timer", "[Timer]\nOnCalendar=daily\n")

        report = self.install()

        native = (self.units / "native.service.d" / guard.DROPIN_NAME).read_text()
        self.assertNotIn("ExecCondition", native)
        self.assertIn("TimeoutStartSec=3h", native)
        self.assertTrue(
            any("native.service" in r and "own check kept" in r for r in report)
        )
        # An unrelated condition is not this guard, so the guard is still added.
        other = (self.units / "other.service.d" / guard.DROPIN_NAME).read_text()
        self.assertIn(
            f"ExecCondition=/usr/bin/python3 {self.script} check --unit %n", other
        )

    def test_template_instances_and_per_unit_policy(self) -> None:
        self.unit("snap@.service")
        self.unit("snap@noon.timer", "[Timer]\nOnCalendar=12:00\n")
        self.unit("mail.service")
        self.unit("mail.timer", "[Timer]\nOnBootSec=5m\n")
        config = guard.Config(units={"mail": EXEMPT, "snap@noon": LIGHT})

        self.install(config)

        snap = (self.units / "snap@noon.service.d" / guard.DROPIN_NAME).read_text()
        self.assertIn("TimeoutStartSec=15min", snap)
        mail = (self.units / "mail.service.d" / guard.DROPIN_NAME).read_text()
        self.assertNotIn("ExecCondition", mail)
        self.assertNotIn("TimeoutStartSec", mail)

    def test_dry_run_writes_nothing_and_remove_undoes_install(self) -> None:
        self.unit("nightly.service")
        self.unit("nightly.timer", "[Timer]\nOnCalendar=daily\n")

        self.assertTrue(self.install(dry_run=True))
        self.assertEqual(list(self.units.glob("*.d")), [])

        self.install()
        foreign = self.units / "nightly.service.d" / "10-mine.conf"
        foreign.write_text("[Service]\nNice=5\n")
        self.install(remove=True)
        self.assertFalse(
            (self.units / "nightly.service.d" / guard.DROPIN_NAME).exists()
        )
        self.assertTrue(
            foreign.exists(), "a drop-in this tool did not write must survive"
        )
        self.assertEqual(guard.guarded_units(self.state), {})


class SensorTests(TempDirCase):
    def test_cpu_temperature_ignores_the_board_zone(self) -> None:
        for index, (zone_type, value) in enumerate(
            [("acpitz", 27800), ("x86_pkg_temp", 91000)]
        ):
            zone = self.root / "thermal" / f"thermal_zone{index}"
            zone.mkdir(parents=True)
            (zone / "type").write_text(zone_type + "\n")
            (zone / "temp").write_text(f"{value}\n")
        self.assertEqual(guard.read_cpu_temp(self.root), 91.0)
        self.assertIsNone(guard.read_cpu_temp(self.root / "absent"))


if __name__ == "__main__":
    unittest.main()
