"""Expire finished deliveries: archive each one, verify the archive, and only then remove it.

Expiry covers processed inbox deliveries, sent outbox deliveries, and what the router has filed
in a drop folder. A drop-folder entry the router has no record of is reported and never removed.
A delivery is held while it is queued, while an item drafted from it waits for review or is still
open in the backlog, and while the repository that received it cannot be seen. Archives are never removed. Anything that cannot be removed is reported after it
has been archived.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import stat
import tarfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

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


def _archived_manifest(archive: Path, name: str) -> dict[str, str]:
    found: dict[str, str] = {}
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            relative = "" if member.name == name else member.name.removeprefix(f"{name}/")
            if member.isreg():
                digest = hashlib.sha256()
                stream = tar.extractfile(member)
                while stream is not None and (chunk := stream.read(1 << 20)):
                    digest.update(chunk)
                found[relative] = "f:" + digest.hexdigest()
            elif member.isdir():
                found[relative] = "d"
            elif member.issym():
                found[relative] = "l:" + member.linkname
            elif member.islnk():  # a second name for a file already in the archive
                original = member.linkname.removeprefix(f"{name}/")
                found[relative] = found["" if member.linkname == name else original]
    return found


def archive(settings: Settings, item: Candidate, month: str) -> tuple[Path, dict[str, str]]:
    """Write and verify a compressed copy. Returns the archive and what it holds."""
    held = common.manifest(item.path, settings.max_files)
    digest = hashlib.sha256(json.dumps(held, sort_keys=True).encode()).hexdigest()[:12]
    folder = settings.archive_dir
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    for part in (item.owner.replace(":", "-"), month):
        folder = common.private_dir(folder / part)
    label = common.slug(f"{item.delivery}-{item.path.name}") or "delivery"
    target = folder / f"{label}-{digest}.tar.gz"
    if not target.exists():
        partial = target.with_name(target.name + ".partial")
        partial.unlink(missing_ok=True)
        descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                with tarfile.open(fileobj=stream, mode="w:gz") as tar:
                    tar.add(item.path, arcname=item.path.name)
                stream.flush()
                os.fsync(stream.fileno())
            if _archived_manifest(partial, item.path.name) != held:
                raise MailError(f"the archive of {item.path.name} does not match; nothing removed")
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)
    elif _archived_manifest(target, item.path.name) != held:
        raise MailError(f"the existing archive of {item.path.name} does not match; nothing removed")
    return target, held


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
    month = common.now_stamp(now)[:7]
    emptied: set[Path] = set()
    waiting: set[str] = set()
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
        try:
            target, contents = archive(settings, item, month)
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
    for folder in emptied:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    return ok
