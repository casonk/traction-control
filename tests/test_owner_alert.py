"""Tests for scripts/owner_alert.py."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import owner_alert  # noqa: E402

SHARED = {"JOB_GUARD_NOTIFY_SIGNAL_TARGET": "shared"}


def test_a_check_uses_its_own_targets_before_the_shared_ones():
    own = {**SHARED, "MINE_GMAIL_TARGET": "own"}
    assert [r.target for r in owner_alert.routes("MINE", own)] == ["own"]
    assert [r.target for r in owner_alert.routes("MINE", SHARED)] == ["shared"]


def test_delivery_needs_at_least_one_channel():
    env = {**SHARED, "JOB_GUARD_NOTIFY_GMAIL_TARGET": "g"}
    quiet = []
    assert owner_alert.send("s", "b", prefix="MINE", environ=env, log=quiet.append,
                            sender=lambda root, route, *_: None if route.service == "gmail" else "down")
    assert not owner_alert.send("s", "b", prefix="MINE", environ=env, log=quiet.append, sender=lambda *_: "down")
    assert not owner_alert.send("s", "b", prefix="MINE", environ={}, log=quiet.append)
