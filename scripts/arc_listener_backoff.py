#!/usr/bin/env python3
"""Stop ARC listeners from crash-looping, with a multiplicative backoff.

The ARC controller recreates a listener pod the moment it dies, so a revoked or
expired GitHub credential makes every scale set's listener restart every few
seconds, which loads k3s, cilium and containerd for as long as the credential
stays bad. This tool, run from a user timer, watches for that and scales the
controller to zero for a while, doubling the wait each time the listeners are
still failing after it comes back (``--base-minutes`` up to ``--max-minutes``).
The delay resets once the listeners have stayed healthy for ``--healthy-minutes``.

After renewing the credential, run it with ``--resume`` to restart at once.
Needs ``kubectl`` and a working kubeconfig; it never touches the secret.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

NAMESPACE = "arc-systems"
CONTROLLER = "arc-gha-rs-controller"
DEFAULT_STATE = Path.home() / ".local/state/arc-listener-backoff/state.json"
YOUNG_SECONDS = 45  # a listener this new, still, is being recreated
MIN_BAD_LISTENERS = 3
GRACE_SECONDS = 180  # after a resume, give listeners time to start before judging
STRIKES_TO_PAUSE = 2  # consecutive bad checks

Kubectl = Callable[[list[str]], str]


def run_kubectl(args: list[str]) -> str:
    proc = subprocess.run(
        ["kubectl", *args], capture_output=True, text=True, timeout=60, check=False
    )
    if proc.returncode:
        raise RuntimeError(f"kubectl {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout


def _epoch(stamp: str) -> float:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def bad_listeners(pods: dict, now: float) -> list[str]:
    """Listener pods that failed or were created moments ago (being recreated)."""
    bad = []
    for pod in pods.get("items", []):
        name = pod["metadata"]["name"]
        if not name.endswith("-listener"):
            continue
        failed = pod.get("status", {}).get("phase") == "Failed"
        young = now - _epoch(pod["metadata"]["creationTimestamp"]) < YOUNG_SECONDS
        if failed or young:
            bad.append(name)
    return bad


def read_state(path: Path) -> dict:
    with contextlib.suppress(Exception):
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def write_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, sort_keys=True) + "\n", encoding="utf-8")


def scale(kubectl: Kubectl, replicas: int) -> None:
    kubectl(["-n", NAMESPACE, "scale", f"deploy/{CONTROLLER}", f"--replicas={replicas}"])


def step(
    kubectl: Kubectl,
    state_path: Path,
    now: float,
    *,
    base_minutes: int = 10,
    max_minutes: int = 360,
    healthy_minutes: int = 30,
) -> str:
    """One check; returns a one-line account of what it did."""
    state = read_state(state_path)
    paused_until = float(state.get("paused_until", 0))
    if paused_until:
        if now < paused_until:
            replicas = json.loads(
                kubectl(["-n", NAMESPACE, "get", f"deploy/{CONTROLLER}", "-o", "json"])
            )["spec"]["replicas"]
            if replicas:
                scale(kubectl, 0)
            return f"paused until {time.strftime('%H:%M', time.localtime(paused_until))}"
        scale(kubectl, 1)
        write_state(
            state_path,
            {"delay_minutes": state.get("delay_minutes", base_minutes), "resumed_at": now},
        )
        return "controller resumed; judging again after the grace period"

    if now - float(state.get("resumed_at", 0)) < GRACE_SECONDS:
        return "grace period after a resume"

    pods = json.loads(kubectl(["-n", NAMESPACE, "get", "pods", "-o", "json"]))
    bad = bad_listeners(pods, now)
    if len(bad) < MIN_BAD_LISTENERS:
        healthy_since = float(state.get("healthy_since") or now)
        state = {k: v for k, v in state.items() if k != "strikes"}
        state["healthy_since"] = healthy_since
        if state.get("delay_minutes") and now - healthy_since >= healthy_minutes * 60:
            state.pop("delay_minutes")
        write_state(state_path, state)
        return f"healthy ({len(bad)} listeners restarting)"

    strikes = int(state.get("strikes", 0)) + 1
    if strikes < STRIKES_TO_PAUSE:
        write_state(state_path, {**state, "strikes": strikes, "healthy_since": None})
        return f"{len(bad)} listeners restarting; confirming on the next check"
    delay = min(int(state.get("delay_minutes", 0)) * 2 or base_minutes, max_minutes)
    scale(kubectl, 0)
    write_state(
        state_path,
        {"delay_minutes": delay, "paused_until": now + delay * 60},
    )
    return f"{len(bad)} listeners crash-looping; controller off for {delay} min"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--base-minutes", type=int, default=10)
    parser.add_argument("--max-minutes", type=int, default=360)
    parser.add_argument("--healthy-minutes", type=int, default=30)
    parser.add_argument(
        "--resume", action="store_true", help="after renewing the credential: restart now"
    )
    args = parser.parse_args(argv)
    try:
        if args.resume:
            args.state.unlink(missing_ok=True)
            scale(run_kubectl, 1)
            print("controller resumed; backoff cleared")
            return 0
        print(
            step(
                run_kubectl,
                args.state,
                time.time(),
                base_minutes=args.base_minutes,
                max_minutes=args.max_minutes,
                healthy_minutes=args.healthy_minutes,
            )
        )
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        print(f"arc-listener-backoff: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
