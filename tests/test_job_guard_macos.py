"""launchd jobs are held, time-limited and run one heavy job at a time, as systemd jobs are."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import job_guard  # noqa: E402
import run_traction_control_job as runner  # noqa: E402

COOL = job_guard.Readings(load_per_core=0.1, cpu_temp_c=None, gpu_temp_c=None)
BUSY = job_guard.Readings(load_per_core=9.0, cpu_temp_c=None, gpu_temp_c=None)


def test_macos_thermal_pressure_holds_a_heavy_job():
    def pmset(text):
        return lambda *_a, **_k: subprocess.CompletedProcess([], 0, stdout=text, stderr="")

    assert job_guard.read_mac_throttled(pmset("CPU_Speed_Limit \t= 70\n")) is True
    assert job_guard.read_mac_throttled(pmset("CPU_Speed_Limit \t= 100\n")) is False
    assert job_guard.read_mac_throttled(pmset("Note: No thermal warning level has been recorded\n")) is False
    hot = job_guard.Readings(load_per_core=0.1, cpu_temp_c=None, gpu_temp_c=None, throttled=True)
    assert job_guard.decide(job_guard.UnitPolicy(), hot, job_guard.Limits())[0] is False
    assert job_guard.decide(job_guard.UnitPolicy(job_class="light"), hot, job_guard.Limits())[0] is True


def admit(tmp_path, readings, **kwargs):
    return runner.admit("job", config=job_guard.Config(), state_dir=tmp_path, readings=lambda: readings, **kwargs)


def test_a_due_interval_job_is_left_for_the_next_poll(tmp_path):
    assert admit(tmp_path, BUSY, wait=False) is None


def test_a_calendar_job_waits_for_the_machine_to_free_up(tmp_path):
    seen = iter([BUSY, BUSY, COOL])
    naps: list[float] = []
    ticket = runner.admit("job", config=job_guard.Config(), state_dir=tmp_path, wait=True,
                          readings=lambda: next(seen), sleep=naps.append)
    assert ticket is not None and len(naps) == 2


def test_only_one_heavy_job_runs_at_a_time(tmp_path):
    first = admit(tmp_path, COOL, wait=False)
    assert admit(tmp_path, COOL, wait=False) is None
    first.close()
    assert admit(tmp_path, COOL, wait=False) is not None


def test_a_job_over_its_time_limit_is_stopped_with_its_children():
    command = ["/bin/sh", "-c", "sleep 30 & wait"]
    assert runner.run_limited(command, 0.5) == 124
    assert runner.run_limited(["/bin/sh", "-c", "exit 3"], 30) == 3


def test_time_limits_are_read_like_the_systemd_drop_in():
    assert runner.seconds("90s") == 90
    assert runner.seconds("30min") == 1800
    assert runner.seconds("3h") == 10800
    assert runner.seconds(None) is None


def test_the_guard_imports_on_apples_python_without_tomllib():
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    code = f"import sys; sys.modules['tomllib'] = None; sys.path.insert(0, {str(scripts)!r}); import run_traction_control_job"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
