#!/usr/bin/env python3
"""Warn the owner before the self-hosted runner access token expires.

GitHub reports a token's expiry in the ``github-authentication-token-expiration`` response header. ``check``
(what the timer runs) asks ``/rate_limit``, which costs no rate limit, with the runner token and alerts once a
day when it expires within ``--warn-days``, or is already rejected. It checks the tokens the local scale sets are
using (the ``runner-auth-*`` Secrets, read with ``kubectl``), or the owner-only token file when the cluster has none
or cannot be asked. A token is sent only to GitHub and never printed.

Targets: ``RUNNER_TOKEN_NOTIFY_*``, else the job guard's (see ``owner_alert.py``).
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import owner_alert  # noqa: E402

API = "https://api.github.com/rate_limit"
HEADER = "github-authentication-token-expiration"
DEFAULT_TOKEN_FILE = Path.home() / ".config" / "traction-control" / "arc-runner" / "github-token"
DEFAULT_STATE = Path.home() / ".local" / "state" / "portfolio-runner-pool" / "token-expiry.json"
RENEW = "Create a new token and rotate it: docs/self-hosted-github-runners.md."

Fetch = Callable[[str], "tuple[int, Mapping[str, str]]"]
Kubectl = Callable[[list[str]], str]


def run_kubectl(arguments: list[str]) -> str:
    result = subprocess.run(["kubectl", *arguments], capture_output=True, text=True, timeout=60, check=True)
    return result.stdout


def cluster_tokens(kubectl: Kubectl) -> list[str]:
    """The distinct tokens in the scale sets' Secrets; empty when the cluster has none or cannot be asked."""
    try:
        items = json.loads(kubectl(["-n", "arc-runners", "get", "secrets", "-o", "json"]))["items"]
        found = {
            base64.b64decode(item["data"]["github_token"]).decode().strip()
            for item in items
            if item["metadata"]["name"].startswith("runner-auth") and "github_token" in item.get("data", {})
        }
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return []
    return sorted(found - {""})


def fetch(token: str) -> tuple[int, Mapping[str, str]]:
    request = urllib.request.Request(
        API, headers={"Authorization": f"Bearer {token}", "User-Agent": "runner-token-expiry"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - a fixed https URL
            return response.status, {k.lower(): v for k, v in response.headers.items()}
    except urllib.error.HTTPError as exc:
        return exc.code, {}


def parse_expiry(text: str) -> datetime:
    """``2026-12-23 10:00:00 UTC`` or with a ``-0500`` offset."""
    text = text.strip().replace(" UTC", " +0000")
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S %z")


def assess(status: int, headers: Mapping[str, str], now: datetime, warn_days: int) -> tuple[str | None, str]:
    """(alert subject or None, one-line account). Raises ValueError when GitHub gave no usable answer."""
    if status == 401:
        return "Runner token rejected", f"GitHub rejects the runner token (expired or revoked). {RENEW}"
    if status != 200:
        raise ValueError(f"GitHub answered {status}")
    stamp = headers.get(HEADER)
    if not stamp:
        return None, "the runner token has no expiry date"
    expires = parse_expiry(stamp)
    left = expires - now
    text = f"the runner token expires {expires:%Y-%m-%d %H:%M %Z} ({left.days} day(s) left)"
    if left > timedelta(days=warn_days):
        return None, text
    return "Runner token expires soon", f"{text}. {RENEW}"


def most_urgent(tokens: list[str], get: Fetch, now: datetime, warn_days: int) -> tuple[str | None, str]:
    """The first assessment that needs an alert, else the first one."""
    results = [assess(*get(token), now, warn_days) for token in tokens]
    results.sort(key=lambda r: (r[0] is None, r[0] != "Runner token rejected"))
    return results[0]


def run(args: argparse.Namespace, *, get: Fetch = fetch, kubectl: Kubectl = run_kubectl,
        now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    tokens = cluster_tokens(kubectl)
    if not tokens:
        try:
            tokens = [args.token_file.read_text(encoding="utf-8").strip()]
        except FileNotFoundError:
            print(f"no runner token in the cluster or at {args.token_file}; nothing to check")
            return 0
        except OSError as exc:
            print(f"error: cannot read {args.token_file}: {exc.strerror}", file=sys.stderr)
            return 1
    try:
        subject, text = most_urgent(tokens, get, now, args.warn_days)
    except (ValueError, OSError) as exc:
        print(f"error: cannot check the runner token: {exc}", file=sys.stderr)
        return 1
    print(text)
    if subject is None:
        args.state.unlink(missing_ok=True)
        return 0
    try:
        state = json.loads(args.state.read_text(encoding="utf-8"))
        last = datetime.fromisoformat(state["alerted"])
        if state["subject"] == subject and now - last < timedelta(hours=23):
            return 0
    except (OSError, ValueError, KeyError):
        pass
    if not owner_alert.send(subject, text, prefix="RUNNER_TOKEN_NOTIFY"):
        return 1
    args.state.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    args.state.write_text(json.dumps({"alerted": now.isoformat(), "subject": subject}) + "\n", encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--token-file", type=Path, default=DEFAULT_TOKEN_FILE)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--warn-days", type=int, default=14)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
