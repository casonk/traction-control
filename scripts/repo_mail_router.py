"""The routing agent: take deliveries from drop folders and outboxes to repository inboxes.

A delivery is a top-level file or folder in a source. Once it has stopped changing, it goes to
the repository named by its ``<name>.route.json`` sidecar (outboxes only), or to the repository a
local model picks. A delivery that belongs to a new project, or that the model cannot place, goes
to the control plane's inbox. The router only moves deliveries; it never writes a backlog.

The inbox receives a verified copy before the original is filed (``sorted/<project>/`` in a drop
folder, ``.outbox/sent/`` in a repository), so an interrupted run loses nothing.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
from collections.abc import Callable
from pathlib import Path

import repo_mail_common as common
from repo_mail_common import BadAnswer, Deferred, MailError, Repo, Settings, Source

SORTED = "sorted"
SENT = "sent"
SIDECAR = ".route.json"
NEW_PROJECT = "new-project"
UNSURE = "unsure"
UNSORTED = "unsorted"
RESERVED_PROJECTS = {UNSORTED, "duplicates", "unknown"}


def _reserved(source: Source) -> set[str]:
    return {SORTED, *(name.casefold() for name in source.reserved)}


def never_routed(source: Source, name: str) -> bool:
    """Whether the router passes over a top-level entry of this name."""
    skip = _reserved(source) | ({SENT} if source.name.startswith("outbox:") else set())
    return common.ignored_name(name) or name.casefold() in skip or name.endswith(SIDECAR)


def pending(source: Source) -> list[Path]:
    """Top-level deliveries waiting in a drop folder or an outbox."""
    found = []
    for entry in sorted(source.path.iterdir()):
        if never_routed(source, entry.name):
            continue
        mode = entry.lstat().st_mode
        if stat.S_ISREG(mode) or stat.S_ISDIR(mode):
            found.append(entry)
    return found


def sources(settings: Settings, repos: dict[str, Repo]) -> list[Source]:
    outboxes = [
        Source(f"outbox:{repo.name}", repo.outbox)
        for repo in repos.values()
        if repo.outbox.is_dir() and not repo.outbox.is_symlink()
    ]
    return [*settings.sources, *outboxes]


def schema(names: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "summary": {"type": "string"},
            "repo": {"type": "string", "enum": [*names, NEW_PROJECT, UNSURE]},
            "new_project": {"type": "string"},
            "reason": {"type": "string"},
        },
        "required": ["summary", "repo", "new_project", "reason"],
    }


def build_prompt(name: str, content: str, repos: dict[str, Repo], earlier: list[str]) -> str:
    catalog = "\n".join(f"- {n}: {r.description or n}" for n, r in sorted(repos.items()))
    history = "\n".join(earlier[-40:]) or "(none)"
    return (
        f"REPOSITORIES:\n{catalog}\n\nEARLIER DELIVERIES:\n{history}\n\n"
        f"DELIVERY NAME: {name}\n<delivery>\n{content}\n</delivery>"
    )


def decide(answer: dict, repos: dict[str, Repo], control: str) -> dict:
    """Validate a routing answer into {destination, project, summary, reason}."""
    choice = answer.get("repo")
    new_name = common.slug(answer.get("new_project"))
    by_slug = {common.slug(name): name for name in repos}
    if choice == NEW_PROJECT and new_name in by_slug:
        choice = by_slug[new_name]  # a "new" project that already has a repository
    if choice in repos:
        destination, project, proposed = choice, choice, ""
    elif choice == NEW_PROJECT and new_name and new_name not in RESERVED_PROJECTS:
        destination, project, proposed = control, new_name, new_name
    else:
        destination, project, proposed = control, UNSORTED, ""
    return {
        "destination": destination,
        "project": project,
        "proposed_project": proposed,
        "summary": common.clean(answer.get("summary"), 300),
        "reason": common.clean(answer.get("reason"), 300),
    }


def explicit_route(source: Source, path: Path, repos: dict[str, Repo]) -> dict | None:
    """The destination an outbox sidecar names, or None when there is no sidecar."""
    sidecar = path.with_name(path.name + SIDECAR)
    if not source.name.startswith("outbox:") or not os.path.lexists(sidecar):
        return None
    try:
        value = common.read_json(sidecar)
    except (ValueError, OSError) as exc:
        raise MailError(f"unreadable route file for {path.name}") from exc
    wanted = str(value.get("to", ""))
    if wanted not in repos:
        raise MailError(f"{path.name} is addressed to an unknown repository")
    return {
        "destination": wanted,
        "project": wanted,
        "proposed_project": "",
        "summary": common.clean(value.get("note"), 300),
        "reason": "addressed by the sender",
    }


def earlier_delivery(routed: dict, key: str, destination: str) -> tuple[str, dict | None]:
    """The record key for this content and its record, or None when it has not been delivered.

    ``key`` names the source and content. Content addressed to ``destination`` counts as delivered
    only if it went there; unaddressed content counts if it went anywhere.
    """
    own = f"{key}>{destination}" if destination else key
    if own in routed:
        return own, routed[own]
    for other, record in routed.items():
        if other == key or other.startswith(f"{key}>"):
            if not destination or record["destination"] == destination:
                return other, record
    return own, None


def delivery_id(fingerprint: str, now: float) -> str:
    return f"{common.now_stamp(now)[:10].replace('-', '')}-{fingerprint}"


def deliver(
    settings: Settings,
    repo: Repo,
    path: Path,
    envelope: dict,
) -> str:
    """Put a verified copy of ``path`` and its envelope in the repository's inbox."""
    common.ensure_mailboxes(repo)
    identifier = envelope["id"]
    final = repo.inbox / identifier
    for existing in (final, repo.inbox / "processed" / identifier):
        if existing.is_dir():
            return identifier  # delivered by an earlier, interrupted run
    staging = repo.inbox / f".staging-{identifier}"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        common.private_dir(staging)
        common.private_dir(staging / "payload")
        common.copy_delivery(path, staging / "payload" / path.name, settings.max_files)
        common.write_json(staging / "delivery.json", envelope)
        os.rename(staging, final)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return identifier


def _shared_dir(path: Path) -> None:
    """A directory the share's other users can write, refusing a planted symlink."""
    try:
        path.mkdir()
    except FileExistsError:
        if not stat.S_ISDIR(path.lstat().st_mode):
            raise MailError(f"not a real directory: {path}") from None
        return
    path.chmod(0o2770)


def file_source(source: Source, path: Path, record: dict, project: str) -> str:
    """Move the original out of the way. Returns its new path relative to the source."""
    if source.name.startswith("outbox:"):
        sent = common.private_dir(source.path / SENT)
        holder = common.private_dir(sent / record["id"])
        sidecar = path.with_name(path.name + SIDECAR)
        target = common.free_name(holder, path.name)
        os.rename(path, target)
        if os.path.lexists(sidecar):
            os.rename(sidecar, holder / sidecar.name)
        return target.relative_to(source.path).as_posix()
    _shared_dir(source.path / SORTED)
    _shared_dir(source.path / SORTED / project)
    target = common.free_name(source.path / SORTED / project, path.name)
    try:
        os.rename(path, target)
    except PermissionError:
        # Moving a folder needs write access to the folder itself, which one created
        # without group write (a web upload) does not give. It stays where it is.
        if not path.is_dir():
            raise
        return path.name
    return target.relative_to(source.path).as_posix()


def route(
    settings: Settings,
    repos: dict[str, Repo],
    state: dict,
    save: Callable[[], None],
    *,
    model: common.Model,
    log: Callable[[str], None],
    now: float,
    dry_run: bool = False,
) -> bool:
    """Route everything waiting. Returns False when something failed."""
    control = settings.control_plane
    if control not in repos:
        log(f"error: control plane repository {control} not found under the portfolio root")
        return False
    routed = state.setdefault("routed", {})
    failures = state.setdefault("failures", {})
    earlier = [f"- {r['name']} -> {r['project']}" for r in routed.values()]
    ok = True
    handled = 0
    for source in sources(settings, repos):
        if not source.path.is_dir():
            log(f"error: source {source.name} is not available")
            ok = False
            continue
        for path in pending(source):
            if handled >= settings.max_deliveries:
                log("delivery limit reached; the rest wait for the next run")
                return ok
            label = f"{source.name}/{path.name}"
            try:
                if not common.settled(path, settings, now):
                    log(f"{label}: still changing; waiting")
                    continue
                print_ = common.fingerprint(path, settings.max_files)
                addressed = explicit_route(source, path, repos)
                wanted = addressed["destination"] if addressed else ""
                key, known = earlier_delivery(routed, f"{source.name}:{print_}", wanted)
                if known and known["location"] == path.name:
                    continue  # already delivered; it could not be moved out of the way
                limit = settings.max_delivery_mb * 1024 * 1024
                if common.size_of(path, settings.max_files) > limit:
                    raise MailError(f"larger than {settings.max_delivery_mb} MB; not routed")
                handled += 1
                if known and known["filed"]:
                    if dry_run:
                        log(f"{label}: same content as an earlier delivery")
                        continue
                    location = file_source(source, path, known, "duplicates")
                    if location != path.name:  # recorded so that it expires too
                        routed[f"{key}:{location}"] = {
                            **known,
                            "location": location,
                            "filed_at": common.now_stamp(now),
                        }
                        save()
                    log(f"{label}: same content as an earlier delivery; filed without routing")
                    continue
                if known is None:
                    decision = addressed
                    if decision is None:
                        content = common.describe(path, settings, settings.max_excerpt_chars)
                        system = (common.PROMPT_DIR / "repo-mail-router.md").read_text("utf-8")
                        try:
                            answer = model(
                                settings,
                                system,
                                build_prompt(path.name, content, repos, earlier),
                                schema(sorted(repos)),
                            )
                            decision = decide(answer, repos, control)
                        except BadAnswer as exc:
                            attempts = failures.get(key, 0) + 1
                            failures[key] = attempts
                            if not dry_run:
                                save()
                            log(f"error: {label}: {exc} (attempt {attempts})")
                            if attempts < settings.max_attempts:
                                ok = False
                                continue
                            decision = decide({"summary": str(exc)}, repos, control)
                    if not common.settled(path, settings, now):
                        log(f"{label}: changed while being read; waiting")
                        continue
                    earlier.append(f"- {path.name} -> {decision['project']}")
                    if dry_run:
                        log(
                            f"{label}: would route to {decision['destination']} "
                            f"({decision['project']}): {decision['reason']}"
                        )
                        continue
                    known = {
                        # Each addressee of the same content gets its own inbox and sent folder.
                        "id": delivery_id(
                            hashlib.sha256(f"{print_}>{wanted}".encode()).hexdigest()[:16]
                            if wanted
                            else print_,
                            now,
                        ),
                        "name": path.name,
                        "source": source.name,
                        "destination": decision["destination"],
                        "project": decision["project"],
                        "location": "",
                        "delivered": False,
                        "filed": False,
                    }
                    envelope = {
                        **decision,
                        "id": known["id"],
                        "name": path.name,
                        "source": source.name,
                        "routed_at": common.now_stamp(now),
                    }
                    known["envelope"] = envelope
                    routed[key] = known
                    failures.pop(key, None)
                    save()
                elif dry_run:
                    continue
                if not known["delivered"]:
                    deliver(settings, repos[known["destination"]], path, known["envelope"])
                    known["delivered"] = True
                    save()
                    log(f"{label}: delivered to the {known['destination']} inbox")
                known["location"] = file_source(source, path, known, known["project"])
                known["filed"] = known["location"] != path.name
                known["filed_at"] = common.now_stamp(now)
                save()
                if not known["filed"]:
                    log(f"{label}: folder is not group-writable; left in place")
            except Deferred as exc:
                log(f"deferred: {exc}")
                return ok
            except (OSError, MailError) as exc:
                log(f"error: {label}: {exc}")
                ok = False
    return ok
