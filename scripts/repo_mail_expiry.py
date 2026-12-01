"""Expire finished deliveries: archive each one, verify both copies, and only then remove it.

Expiry covers processed inbox deliveries, sent outbox deliveries, and what the router has filed
in a drop folder. A drop-folder entry the router has no record of is reported and never removed.
A delivery is held while it is queued, while an item drafted from it waits for review or is still
open in the backlog, and while the repository that received it cannot be seen. Nothing is removed
unless it can be archived encrypted in two places (``repo_mail_archive``). Archives are never
removed. Anything that cannot be removed is reported after it has been archived.
"""

from __future__ import annotations

import datetime
import os
import shutil
import stat
import tarfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import repo_mail_archive as vaults
import repo_mail_common as common
import repo_mail_inbox as inbox
from repo_mail_common import MailError, Repo, Settings, Source
from repo_mail_router import SENT, SORTED


@dataclass(frozen=True)
class Candidate:
    owner: str  # repository or source name; the archive folder
    path: Path
    since: float  # when it was finished with
    delivery: str  # delivery id
    left_in_place: bool = False
    destination: str = ""  # for a drop-folder entry: the repository that received it


def _changed(path: Path, limit: int) -> float:
    return max(max(i.st_mtime, i.st_ctime) for _, _, i in common.entries(path, limit))


def _stamp(value: str) -> float:
    return datetime.datetime.fromisoformat(value).timestamp()


def held_deliveries(repos: dict[str, Repo]) -> set[str]:
    """Ids of deliveries still queued, or that unfinished work came from."""
    held: set[str] = set()
    for repo in repos.values():
        if common.mailbox_problem(repo):
            continue
        for folder in inbox.delivery_dirs(repo.inbox):
            held.add(str(common.read_json(folder / "delivery.json").get("id", "")))
        drafts = inbox.load_drafts(repo)
        if drafts:
            backlog = inbox.read_backlog(repo)
            for draft in drafts.values():
                if inbox.holds_sources(draft, backlog):
                    held.update(draft["deliveries"])
    return held


def candidates(settings: Settings, repos: dict[str, Repo], state: dict) -> Iterator[Candidate]:
    for repo in repos.values():
        if common.mailbox_problem(repo):
            continue
        for folder in inbox.delivery_dirs(repo.inbox / inbox.PROCESSED):
            envelope = common.read_json(folder / "delivery.json")
            since = (
                _stamp(envelope["processed_at"])
                if "processed_at" in envelope
                else _changed(folder, settings.max_files)
            )
            yield Candidate(repo.name, folder, since, str(envelope.get("id", "")))
        sent = repo.outbox / SENT
        if sent.is_dir() and not sent.is_symlink():
            for folder in sorted(sent.iterdir()):
                yield Candidate(
                    repo.name, folder, _changed(folder, settings.max_files), folder.name
                )
    for source in settings.sources:
        for path, record in _filed(source, state):
            if not os.path.lexists(path) or path.is_symlink():
                continue
            yield Candidate(
                source.name,
                path,
                _stamp(record["filed_at"]),
                record["id"],
                record["location"] == record["name"],
                record["destination"],
            )


def _filed(source: Source, state: dict) -> Iterator[tuple[Path, dict]]:
    """What the router filed in (or left in) a drop folder, according to its own records."""
    for record in state.get("routed", {}).values():
        location = record.get("location", "")
        if record["source"] != source.name or "filed_at" not in record:
            continue
        inside = location.startswith(f"{SORTED}/") and ".." not in location.split("/")
        if inside or location == record["name"]:
            yield source.path / location, record


def untracked(settings: Settings, state: dict) -> list[Path]:
    """Entries under a drop folder's ``sorted/`` that expiry will never touch."""
    found: list[Path] = []
    for source in settings.sources:
        root = source.path / SORTED
        if not root.is_dir() or root.is_symlink():
            continue
        known = {path for path, _ in _filed(source, state)}
        for project in sorted(root.iterdir()):
            if project.is_dir() and not project.is_symlink():
                found += [
                    p for p in sorted(project.iterdir()) if p not in known and p.name[0] != "."
                ]
    return found


def removable(path: Path, limit: int) -> bool:
    """Whether the whole delivery can be removed, so that removal never stops halfway."""
    if not os.access(path.parent, os.W_OK | os.X_OK):
        return False
    return all(
        os.access(item, os.W_OK | os.X_OK)
        for _, item, info in common.entries(path, limit)
        if stat.S_ISDIR(info.st_mode)
    )


def expire(
    settings: Settings,
    repos: dict[str, Repo],
    state: dict,
    save: Callable[[], None],
    *,
    log: Callable[[str], None],
    now: float,
    dry_run: bool = False,
) -> bool:
    ok = True
    held = held_deliveries(repos)
    stuck = state.setdefault("unremovable", {})
    for path in [p for p in stuck if not os.path.lexists(p)]:
        del stuck[path]
    stamp = common.now_stamp(now)
    emptied: set[Path] = set()
    waiting: set[str] = set()
    vault, unavailable, kept = None, "", 0
    try:
        vault = vaults.open_vault(settings)
    except (OSError, MailError) as exc:
        unavailable = str(exc)
    for item in list(candidates(settings, repos, state)):
        if now - item.since < settings.retention_days * 86400:
            continue
        label = f"{item.owner}/{item.path.name}"
        if item.delivery and item.delivery in held:
            waiting.add(item.delivery)
            continue
        owner = repos.get(item.destination) if item.destination else None
        if item.destination and (owner is None or common.mailbox_problem(owner)):
            log(f"{label}: expired, but held because its repository cannot be checked")
            continue
        if dry_run:
            log(f"{label}: would archive and remove")
            continue
        if vault is None:
            kept += 1
            continue
        try:
            target, contents = vaults.store(
                vault,
                state,
                item.path,
                owner=item.owner,
                delivery=item.delivery,
                stamp=stamp,
                limit=settings.max_files,
            )
            save()
            if common.manifest(item.path, settings.max_files) != contents:
                raise MailError(f"{item.path.name} changed while it was archived; kept")
            if not removable(item.path, settings.max_files):
                if str(item.path) not in stuck:
                    log(f"{label}: archived to {target}, but it cannot be removed (permissions)")
                stuck[str(item.path)] = str(target)
                save()
                continue
            if item.path.is_dir():
                shutil.rmtree(item.path)
            else:
                item.path.unlink()
            stuck.pop(str(item.path), None)
            if item.path.parent.parent.name == SORTED:
                emptied.add(item.path.parent)
            if item.left_in_place:  # the same content arriving again is now a new arrival
                for record in state.get("routed", {}).values():
                    if record["source"] == item.owner and record["location"] == item.path.name:
                        record.update(location="expired", filed=True)
            save()
            log(f"{label}: archived to {target} and removed")
        except (OSError, MailError, tarfile.TarError, KeyError) as exc:
            log(f"error: {label}: {exc}")
            ok = False
    if waiting:
        log(f"{len(waiting)} expired delivery(ies) held for unfinished work")
    if kept:
        log(f"error: archiving is unavailable, so {kept} expired delivery(ies) kept: {unavailable}")
        ok = False
    if vault is not None and not dry_run:
        for copied, message in vaults.copy_missing(vault, state):
            log(message)
            ok &= copied
    for folder in emptied:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    return ok
