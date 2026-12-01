"""Encrypted archives of expired deliveries, with a second copy on another filesystem.

An archive is a gzip-compressed tar stream encrypted with age to public recipients. It is
written, decrypted and compared with the original, then copied to the backup folder and
compared byte for byte; only then may the original be removed. Both folders must already
exist, so that an unmounted disk stops archiving instead of filling the disk underneath.
Archives are never deleted. The age identity is used only to verify and restore.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

import repo_mail_common as common
import state_dataset_backup as datasets
from repo_mail_common import MailError, Settings

SUFFIX = ".tar.gz.age"


@dataclass(frozen=True)
class Vault:
    primary: Path
    backup: Path
    recipients: tuple[str, ...]
    identity: Path


def _same_filesystem(first: Path, second: Path) -> bool:
    return first.stat().st_dev == second.stat().st_dev


def open_vault(settings: Settings) -> Vault:
    """Everything archiving needs, or a MailError naming what is missing."""
    if shutil.which("age") is None:
        raise MailError("age is not installed")
    listed = settings.archive_recipients_from
    if listed:
        listed = str(settings.portfolio_root / Path(listed).expanduser())
    try:
        recipients = datasets.recipients(
            {"recipients": list(settings.archive_recipients), "recipients_from": listed}
        )
    except datasets.BackupError:
        raise MailError(
            "no age recipients (set archive_recipients_from or archive_recipients)"
        ) from None
    identity = Path(settings.archive_identity).expanduser()
    if not settings.archive_identity or not identity.is_file():
        raise MailError("archive_identity is not set to an age identity file")
    if not settings.archive_backup_dir:
        raise MailError("archive_backup_dir is not set")
    primary = settings.archive_dir
    backup = Path(settings.archive_backup_dir).expanduser()
    for name, folder in (("archive_dir", primary), ("archive_backup_dir", backup)):
        if not folder.is_dir():
            raise MailError(f"{name} does not exist (create it, or mount its disk): {folder}")
    if _same_filesystem(primary, backup):
        raise MailError("archive_backup_dir is on the same filesystem as archive_dir")
    return Vault(primary, backup, tuple(recipients), identity)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with common.open_regular(path) as stream:
        while chunk := stream.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


@contextmanager
def _decrypted(vault: Vault, archive: Path) -> Iterator[tarfile.TarFile]:
    """The archive as a tar stream; fails unless age decrypts all of it."""
    process = subprocess.Popen(
        ["age", "--decrypt", "--identity", str(vault.identity), str(archive)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    assert process.stdout is not None
    try:
        try:
            with tarfile.open(fileobj=process.stdout, mode="r|gz") as tar:
                yield tar
            while process.stdout.read(1 << 20):  # let age check the end of the file
                pass
        except tarfile.FilterError as exc:
            raise MailError(f"{archive.name}: refused to extract a member: {exc}") from exc
        except (tarfile.TarError, EOFError) as exc:
            raise MailError(f"{archive.name} cannot be decrypted and read") from exc
        if process.wait():
            raise MailError(f"{archive.name} cannot be decrypted and read")
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.kill()
        process.wait()


def contents(vault: Vault, archive: Path, name: str | None = None) -> dict[str, str]:
    """Decrypt and read the whole archive; the manifest of what it holds under ``name``."""
    found: dict[str, str] = {}
    with _decrypted(vault, archive) as tar:
        for member in tar:
            top = name if name is not None else member.name.split("/")[0]
            relative = "" if member.name == top else member.name.removeprefix(f"{top}/")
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
                original = member.linkname.removeprefix(f"{top}/")
                found[relative] = found["" if member.linkname == top else original]
    return found


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


@contextmanager
def _new_file(target: Path) -> Iterator[Path]:
    """An owner-only partial file that becomes ``target`` only if the block succeeds."""
    partial = target.with_name(target.name + ".partial")
    partial.unlink(missing_ok=True)
    os.close(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    try:
        yield partial
        _sync(partial)
        os.replace(partial, target)
        _sync(target.parent)
    finally:
        partial.unlink(missing_ok=True)


def _encrypt(vault: Vault, source: Path, output: Path) -> None:
    command = ["age", *(arg for r in vault.recipients for arg in ("--recipient", r))]
    with output.open("wb") as stream:
        process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=stream, stderr=subprocess.DEVNULL
        )
        assert process.stdin is not None
        try:
            with tarfile.open(fileobj=process.stdin, mode="w|gz") as tar:
                tar.add(source, arcname=source.name)
            process.stdin.close()
            if process.wait():
                raise MailError("age could not encrypt the archive; check the recipients")
        except BrokenPipeError:
            raise MailError("age could not encrypt the archive; check the recipients") from None
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            with suppress(OSError):
                process.stdin.close()


def _folders(root: Path, relative: Path) -> Path:
    for part in relative.parent.parts:
        root = common.private_dir(root / part)
    return root / relative.name


def mirror(vault: Vault, archive: Path) -> Path:
    """Make the backup copy identical to a verified archive."""
    target = _folders(vault.backup, archive.relative_to(vault.primary))
    wanted = sha256(archive)
    if target.is_file() and not target.is_symlink() and sha256(target) == wanted:
        return target
    with _new_file(target) as partial:
        shutil.copyfile(archive, partial)
        _sync(partial)
        if sha256(partial) != wanted:
            raise MailError(f"the backup copy of {archive.name} does not match; nothing removed")
    return target


def store(
    vault: Vault,
    state: dict,
    source: Path,
    *,
    owner: str,
    delivery: str,
    stamp: str,
    limit: int,
) -> tuple[Path, dict[str, str]]:
    """Archive ``source`` in both folders, verified. Returns the archive and what it holds."""
    held = common.manifest(source, limit)
    digest = hashlib.sha256(json.dumps(held, sort_keys=True).encode()).hexdigest()[:12]
    # Delivery names stay inside the encrypted file.
    key = hashlib.sha256(f"{delivery}\0{source.name}".encode()).hexdigest()[:16]
    relative = Path(owner.replace(":", "-"), stamp[:7], f"{key}-{digest}{SUFFIX}")
    target = _folders(vault.primary, relative)
    if target.exists():
        if contents(vault, target, source.name) != held:
            raise MailError(
                f"the existing archive of {source.name} does not match; nothing removed"
            )
    else:
        with _new_file(target) as partial:
            _encrypt(vault, source, partial)
            if contents(vault, partial, source.name) != held:
                raise MailError(f"the archive of {source.name} does not match; nothing removed")
    mirror(vault, target)
    records = state.setdefault("archives", {})
    records.setdefault(
        relative.as_posix(),
        {"owner": owner, "name": source.name, "delivery": delivery, "archived_at": stamp},
    )["sha256"] = sha256(target)
    return target, held


def _under(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob(f"*{SUFFIX}") if p.is_file()}


def names(vault: Vault, state: dict) -> list[str]:
    """Every archive known from the records or found in either folder."""
    return sorted(set(state.get("archives", {})) | _under(vault.primary) | _under(vault.backup))


def copy_missing(vault: Vault, state: dict) -> Iterator[tuple[bool, str]]:
    """Give every archive that lacks a backup copy one, after checking it."""
    for name in sorted(_under(vault.primary) - _under(vault.backup)):
        archive = vault.primary / name
        try:
            recorded = state.get("archives", {}).get(name, {}).get("sha256")
            if recorded:
                if sha256(archive) != recorded:
                    raise MailError("it no longer matches its recorded checksum")
            else:
                contents(vault, archive)
            mirror(vault, archive)
            yield True, f"{name}: copied to the backup folder"
        except (OSError, MailError) as exc:
            yield False, f"error: {name}: no backup copy: {exc}"


def problems(vault: Vault, state: dict) -> list[str]:
    """What is wrong with the stored copies, judged by presence and size (``verify`` reads them)."""
    found: list[str] = []
    for name in names(vault, state):
        first, second = vault.primary / name, vault.backup / name
        if not first.is_file() and not second.is_file():
            found.append(f"archive is gone from both folders: {name}")
        elif not first.is_file():
            found.append(f"archive is only in the backup folder: {name}")
        elif not second.is_file():
            found.append(f"archive has no backup copy: {name}")
        elif first.stat().st_size != second.stat().st_size:
            found.append(f"archive copies differ in size: {name}")
    return found


def check(vault: Vault, state: dict, name: str, archive: Path) -> str:
    """Why this copy of an archive is unusable, or an empty string."""
    if not archive.is_file():
        return "missing"
    try:
        recorded = state.get("archives", {}).get(name, {}).get("sha256")
        if recorded and sha256(archive) != recorded:
            return "does not match its recorded checksum"
        contents(vault, archive)
    except (OSError, MailError) as exc:
        return str(exc)
    return ""


def restore(vault: Vault, state: dict, name: str, destination: Path) -> Path:
    """Extract one archive, from whichever copy is sound, into a new or empty folder."""
    if name not in names(vault, state):
        raise MailError(f"no such archive: {name} (see: archive list)")
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise MailError(f"not an empty folder: {destination}")
    for root in (vault.primary, vault.backup):
        if not check(vault, state, name, root / name):
            destination.mkdir(parents=True, exist_ok=True, mode=0o700)
            with _decrypted(vault, root / name) as tar:
                tar.extractall(destination, filter="data")
            return root / name
    raise MailError(f"neither copy of {name} is sound")
