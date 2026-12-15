import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import arc_listener_backoff as arc  # noqa: E402

NOW = 1_800_000_000.0


def stamp(age: float) -> str:
    import datetime

    return datetime.datetime.fromtimestamp(NOW - age, datetime.UTC).isoformat()


def pods(n_bad: int, n_ok: int = 3) -> str:
    items = [
        {
            "metadata": {"name": f"r{i}-ci-x-listener", "creationTimestamp": stamp(5)},
            "status": {"phase": "Failed"},
        }
        for i in range(n_bad)
    ] + [
        {
            "metadata": {"name": f"ok{i}-ci-x-listener", "creationTimestamp": stamp(9999)},
            "status": {"phase": "Running"},
        }
        for i in range(n_ok)
    ]
    items.append({"metadata": {"name": "controller", "creationTimestamp": stamp(1)}, "status": {}})
    return json.dumps({"items": items})


class Fake:
    def __init__(self, bad: int, replicas: int = 1):
        self.bad, self.replicas, self.scaled = bad, replicas, []

    def __call__(self, args: list[str]) -> str:
        if args[2] == "scale":
            self.replicas = int(args[4].split("=")[1])
            self.scaled.append(self.replicas)
            return ""
        if args[2:4] == ["get", "pods"]:
            return pods(self.bad)
        return json.dumps({"spec": {"replicas": self.replicas}})


class BackoffTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.state = Path(self._tmp.name) / "s.json"

    def step(self, kube, t):
        return arc.step(kube, self.state, NOW + t)

    def test_healthy_listeners_are_left_alone(self):
        kube = Fake(bad=1)
        self.assertIn("healthy", self.step(kube, 0))
        self.assertEqual(kube.scaled, [])

    def test_a_crash_loop_pauses_after_confirmation_and_doubles_each_time(self):
        kube = Fake(bad=5)
        self.assertIn("confirming", self.step(kube, 0))
        self.assertIn("off for 10 min", self.step(kube, 60))
        self.assertEqual(kube.scaled, [0])
        self.assertIn("paused", self.step(kube, 120))
        self.assertIn("resumed", self.step(kube, 60 + 600))
        self.assertEqual(kube.scaled, [0, 1])
        t = 60 + 600
        self.assertIn("grace", self.step(kube, t + 60))
        t += 200
        self.assertIn("confirming", self.step(kube, t))
        self.assertIn("off for 20 min", self.step(kube, t + 60))
        state = json.loads(self.state.read_text())
        self.assertEqual(state["delay_minutes"], 20)

    def test_the_delay_is_capped(self):
        self.state.write_text(json.dumps({"delay_minutes": 300, "strikes": 1}))
        self.assertIn("off for 360 min", self.step(Fake(bad=5), 0))

    def test_a_pause_is_enforced_if_the_controller_came_back(self):
        self.state.write_text(json.dumps({"delay_minutes": 10, "paused_until": NOW + 300}))
        kube = Fake(bad=0, replicas=1)
        self.step(kube, 0)
        self.assertEqual(kube.scaled, [0])

    def test_the_delay_resets_after_a_healthy_spell(self):
        kube = Fake(bad=0)
        self.state.write_text(json.dumps({"delay_minutes": 40, "healthy_since": NOW - 3600}))
        self.step(kube, 0)
        self.assertNotIn("delay_minutes", json.loads(self.state.read_text()))


if __name__ == "__main__":
    unittest.main()
