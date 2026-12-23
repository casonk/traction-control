"""Tests for scripts/runner_token_expiry.py (offline: GitHub and the senders are stubs)."""

from __future__ import annotations

import argparse
import base64
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import runner_token_expiry as expiry  # noqa: E402

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
SECRET = "test-token-value"


@pytest.fixture
def sent(monkeypatch):
    messages: list[tuple[str, str]] = []

    def fake(subject, body, **_kwargs):
        messages.append((subject, body))
        return True

    monkeypatch.setattr(expiry.owner_alert, "send", fake)
    return messages


def options(tmp_path: Path) -> argparse.Namespace:
    token = tmp_path / "token"
    token.write_text(SECRET + "\n")
    return argparse.Namespace(token_file=token, state=tmp_path / "state.json", warn_days=14)


def no_cluster(_arguments):
    raise OSError("no cluster")


def check(args, **kwargs):
    kwargs.setdefault("kubectl", no_cluster)
    return expiry.run(args, **kwargs)


def github(days: float | None = None, status: int = 200):
    def get(token):
        assert token == SECRET
        if days is None:
            return status, {}
        when = NOW + timedelta(days=days)
        return status, {expiry.HEADER: when.strftime("%Y-%m-%d %H:%M:%S UTC")}

    return get


def test_a_distant_expiry_is_quiet(tmp_path, sent, capsys):
    assert check(options(tmp_path), get=github(60), now=NOW) == 0
    assert sent == []
    assert "60 day(s) left" in capsys.readouterr().out


def test_a_near_expiry_alerts_once_a_day_without_the_token(tmp_path, sent, capsys):
    args = options(tmp_path)
    check(args, get=github(5), now=NOW)
    check(args, get=github(5), now=NOW + timedelta(hours=1))
    assert len(sent) == 1
    check(args, get=github(5), now=NOW + timedelta(hours=24))
    assert len(sent) == 2
    assert SECRET not in capsys.readouterr().out + str(sent)


def test_a_rejected_token_alerts(tmp_path, sent):
    check(options(tmp_path), get=github(status=401), now=NOW)
    assert sent[0][0] == "Runner token rejected"


def test_an_offset_timestamp_is_read(tmp_path):
    assert expiry.parse_expiry("2026-12-02 07:00:00 -0500") == NOW + timedelta(days=1)


def test_an_unusable_answer_fails_without_alerting(tmp_path, sent):
    assert check(options(tmp_path), get=github(status=503), now=NOW) == 1
    assert sent == []


def test_a_failed_send_is_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(expiry.owner_alert, "send", lambda *a, **k: False)
    args = options(tmp_path)
    assert check(args, get=github(1), now=NOW) == 1
    assert not args.state.exists()


def test_no_token_file_is_not_an_error(tmp_path):
    args = argparse.Namespace(token_file=tmp_path / "absent", state=tmp_path / "s", warn_days=14)
    assert check(args, get=github(1), now=NOW) == 0


def test_the_token_the_cluster_uses_is_checked_without_a_file(tmp_path, sent):
    encoded = base64.b64encode(SECRET.encode()).decode()
    secrets = {"items": [{"metadata": {"name": "runner-auth-a-ci"}, "data": {"github_token": encoded}},
                         {"metadata": {"name": "other"}, "data": {"github_token": "eA=="}}]}
    args = argparse.Namespace(token_file=tmp_path / "absent", state=tmp_path / "s", warn_days=14)
    assert check(args, kubectl=lambda _a: json.dumps(secrets), get=github(3), now=NOW) == 0
    assert len(sent) == 1
