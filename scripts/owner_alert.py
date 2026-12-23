"""Send the owner one alert on the configured channels, for the scheduled checks.

Targets come from ``<PREFIX>_{SIGNAL,TELEGRAM,GMAIL}_TARGET`` (and an optional ``..._CONFIG``). A check
names its own prefix and falls back to the job guard's, so one set of targets serves every check.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import job_guard_notify as notify  # noqa: E402

SHARED_PREFIX = "JOB_GUARD_NOTIFY"
Sender = Callable[..., "str | None"]


def routes(prefix: str, environ: Mapping[str, str]) -> list[notify.Route]:
    for name in (prefix, SHARED_PREFIX):
        found = [
            notify.Route(channel, environ[f"{name}_{channel.upper()}_TARGET"],
                         environ.get(f"{name}_{channel.upper()}_CONFIG"))
            for channel in notify.CHANNELS
            if environ.get(f"{name}_{channel.upper()}_TARGET")
        ]
        if found:
            return found
    return []


def send(
    subject: str,
    body: str,
    *,
    prefix: str,
    environ: Mapping[str, str] | None = None,
    sender: Sender | None = None,
    log: Callable[[str], None] = print,
) -> bool:
    """True when at least one channel delivered; the caller remembers an alert only then."""
    found = routes(prefix, os.environ if environ is None else environ)
    if not found:
        log(f"alert not sent: no {prefix}_*_TARGET or {SHARED_PREFIX}_*_TARGET is set")
        return False
    delivered = False
    for route in found:
        error = (sender or notify.send)(notify.shock_relay_root(), route, subject, body)
        log(f"alert via {route.service}: " + ("sent" if error is None else f"FAILED ({error})"))
        delivered = delivered or error is None
    return delivered
