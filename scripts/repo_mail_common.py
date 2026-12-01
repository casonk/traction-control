"""Shared pieces of portfolio repo mail: settings, repositories, mailboxes, content and services.

Every repository has two local folders, ``.inbox/`` and ``.outbox/``. Each ignores itself with
its own ``.gitignore``, so no tracked file changes and nothing delivered can be committed. They
are hidden so that package discovery, test collection and linters never see delivered files.

Delivered content is untrusted: nothing in it is executed or extracted to disk, symlinks are not
followed, and both services it is sent to must be on loopback. See ``docs/repo-mail.md``.
"""

from __future__ import annotations

import datetime
import hashlib
import http.cookiejar
import ipaddress
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tomllib
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, fields, replace
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

import repository_visibility as visibility

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO_ROOT / "config" / "repo-mail.local.toml"
PROMPT_DIR = REPO_ROOT / "config" / "prompts"
INBOX = ".inbox"
OUTBOX = ".outbox"
MAILBOXES = (INBOX, OUTBOX)
PARTIAL_SUFFIXES = (".part", ".partial", ".crdownload", ".filepart", ".download", ".tmp")
_TEXT_SUFFIX_LIST = """
.md .markdown .txt .rst .org .json .jsonl .yaml .yml .toml .ini .cfg .conf .csv .tsv .xml
.html .htm .css .js .ts .tsx .jsx .py .sh .bash .go .rs .c .h .cpp .hpp .java .kt .swift .rb
.php .sql .puml .tex .r .m .ps1 .lua .proto .gradle .dockerfile
"""
TEXT_SUFFIXES = frozenset(_TEXT_SUFFIX_LIST.split())
# Never read these, even locally: their contents must not be echoed into a backlog.
SECRET_NAME = re.compile(
    r"(^\.env(\.|$)|client_secret|credential|passw(or)?d|secret|token|id_(rsa|ed25519|ecdsa)"
    r"|\.(pem|key|p12|pfx|kdbx|keyx|ovpn|asc|gpg)$)",
    re.IGNORECASE,
)
SECRET_VALUE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|\b(gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16})\b"
    r"|((?:password|passwd|secret|token|api[_-]?key)[\"']?\s*[:=]\s*)[\"']?[^\s\"',]{6,}",
    re.IGNORECASE | re.DOTALL,
)
README_FIRST = re.compile(r"(readme|todo|notes|roadmap|overview|vision|plan)", re.IGNORECASE)


class MailError(Exception):
    """A mail operation cannot be done safely."""


class Deferred(Exception):
    """The model cannot be used right now; try again on a later run."""


class BadAnswer(Exception):
    """The model answered, but not with something usable."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Source:
    """A drop folder outside the repositories, such as a temporary folder on a file share."""

    name: str
    path: Path
    reserved: tuple[str, ...] = ()


@dataclass(frozen=True)
class Settings:
    portfolio_root: Path = REPO_ROOT.parents[1]
    control_plane: str = "traction-control"
    state_file: Path = Path.home() / ".local/state/portfolio-mail/state.json"
    archive_dir: Path = Path.home() / ".local/share/portfolio-mail/archive"
    archive_backup_dir: str = ""  # on another filesystem; nothing expires without it
    archive_recipients_from: str = ""  # TOML with [scopes.global] recipients
    archive_recipients: tuple[str, ...] = ()  # or age public keys listed here
    archive_identity: str = ""  # age identity file, used to verify and restore
    visibility_dir: Path = REPO_ROOT / "config" / "repository-visibility"
    ollama_url: str = "http://127.0.0.1:11434"
    model: str = "qwen3:14b"  # routing
    inbox_model: str = "qwen3:14b"  # drafting; a stronger model consolidates better
    context_tokens: int = 32768
    clockwork_url: str = "http://127.0.0.1:5000"  # "" keeps review on the command line only
    settle_seconds: int = 300
    retention_days: int = 30
    review_max_age_days: int = 7
    model_timeout: int = 900
    max_deliveries: int = 10  # routed, or read in one inbox batch
    max_delivery_mb: int = 1024
    max_excerpt_chars: int = 30000  # routing, per delivery
    max_batch_chars: int = 48000  # inbox processing, all deliveries of one batch
    max_file_chars: int = 6000
    max_files: int = 5000
    max_items: int = 5  # backlog items per inbox batch
    max_attempts: int = 3
    sources: tuple[Source, ...] = ()


def require_loopback(url: str, name: str) -> None:
    """Delivered content stays on this host, so both services must be loopback."""
    host = (urlsplit(url).hostname or "").lower()
    if host == "localhost":
        return
    try:
        if ipaddress.ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    raise ValueError(f"{name} must point to localhost or a loopback address")


def load_settings(path: Path | None) -> Settings:
    values: dict = {}
    if path is not None and path.exists():
        with path.open("rb") as stream:
            values = tomllib.load(stream)
    defaults = Settings()
    known = {f.name for f in fields(Settings)}
    unknown = sorted(set(values) - known)
    if unknown:
        raise ValueError(f"unknown settings in {path}: {', '.join(unknown)}")
    converted: dict = {}
    for name, value in values.items():
        default = getattr(defaults, name)
        if name == "sources":
            converted[name] = tuple(_source(entry) for entry in value)
        elif name == "archive_recipients":
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ValueError("setting archive_recipients must be a list of age public keys")
            converted[name] = tuple(value)
        elif isinstance(default, Path):
            converted[name] = Path(str(value)).expanduser()
        elif type(value) is not type(default):
            raise ValueError(f"setting {name} must be of type {type(default).__name__}")
        else:
            converted[name] = value
    settings = replace(defaults, **converted)
    require_loopback(settings.ollama_url, "ollama_url")
    if settings.clockwork_url:
        require_loopback(settings.clockwork_url, "clockwork_url")
    if settings.retention_days < 1:
        raise ValueError("retention_days must be at least 1")
    return settings


def _source(entry: object) -> Source:
    if not isinstance(entry, dict) or set(entry) - {"name", "path", "reserved"}:
        raise ValueError("each source needs a name and a path, and may list reserved names")
    name, path = str(entry.get("name", "")), str(entry.get("path", ""))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) or not path:
        raise ValueError("a source needs a lowercase hyphenated name and a path")
    return Source(name, Path(path).expanduser(), tuple(str(r) for r in entry.get("reserved", [])))


# ---------------------------------------------------------------------------
# Repositories
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Repo:
    name: str
    path: Path
    group: str
    description: str = ""
    visibility: str = "unclassified"

    @property
    def inbox(self) -> Path:
        return self.path / INBOX

    @property
    def outbox(self) -> Path:
        return self.path / OUTBOX


def _checkouts(root: Path, depth: int = 3) -> Iterator[Path]:
    """Main checkouts (``.git`` is a directory) up to ``depth`` levels below ``root``."""
    for child in sorted(root.iterdir()):
        if child.is_symlink() or not child.is_dir():
            continue
        if child.name.startswith(".") or child.name in {"archive-repos", "vendor", "node_modules"}:
            continue
        if (child / ".git").is_dir():
            yield child
        elif not (child / ".git").exists() and depth > 1:
            yield from _checkouts(child, depth - 1)


def _origin_slug(path: Path) -> str:
    done = subprocess.run(
        ["git", "-C", str(path), "config", "--get", "remote.origin.url"],
        capture_output=True,
        text=True,
        check=False,
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    )
    url = done.stdout.strip().removesuffix("/").removesuffix(".git")
    parts = re.split(r"[/:]", url)
    return "/".join(parts[-2:]) if len(parts) >= 2 else ""


def load_registry(settings: Settings):
    """(registry pair, common words), or None when it cannot be trusted."""
    base = settings.visibility_dir
    private, public = base / "private.local.json", base / "public.local.json"
    local_private = base / "local-private.local.json"
    words = base / "common-words.local.json"
    try:
        pair = visibility.load_pair(
            private, public, local_private if local_private.is_file() else None
        )
        common = visibility.read_common_words(words if words.is_file() else None, pair)
    except (visibility.RegistryError, OSError):
        return None
    return pair, common


def discover_repos(settings: Settings) -> dict[str, Repo]:
    registry = load_registry(settings)
    found: dict[str, Repo] = {}
    for path in _checkouts(settings.portfolio_root):
        parent = path.parent.relative_to(settings.portfolio_root)
        group = (
            parent.parts[0].removesuffix("-repos")
            if len(parent.parts) == 1 and parent.parts[0].endswith("-repos")
            else "dedicated"
        )
        description = ""
        try:
            with (path / ".github" / "repository.toml").open("rb") as stream:
                description = str(tomllib.load(stream).get("repository", {}).get("description", ""))
        except (OSError, tomllib.TOMLDecodeError):
            pass
        seen = "unclassified"
        if registry is not None:
            slug = _origin_slug(path)
            seen = registry[0].classification(slug or f"local/{path.name}")
        name = path.name
        if name in found:  # two checkouts with one directory name
            name = path.relative_to(settings.portfolio_root).as_posix().replace("/", "-")
        found[name] = Repo(name, path, group, " ".join(description.split())[:200], seen)
    return found


def find_repo(repos: dict[str, Repo], wanted: str) -> Repo:
    """A repository by name or by a path inside it."""
    if wanted in repos:
        return repos[wanted]
    resolved = Path(wanted).expanduser().resolve()
    for repo in repos.values():
        if resolved == repo.path.resolve() or repo.path.resolve() in resolved.parents:
            return repo
    raise MailError(f"unknown repository: {wanted}")


def privacy_problem(settings: Settings, repo: Repo, text: str) -> str:
    """Why this text must not be written into the repository's tracked files, or ""."""
    if repo.visibility == "private":
        return ""
    if SECRET_VALUE.search(text):
        return "it looks like it contains a secret"
    registry = load_registry(settings)
    if registry is None:
        return "the visibility registry cannot be read, so private names cannot be checked"
    if visibility.names_private_repository(registry[0], text, registry[1]):
        return "it names a private repository and this repository is not private"
    return ""


# ---------------------------------------------------------------------------
# Mailboxes and files
# ---------------------------------------------------------------------------


def private_dir(path: Path) -> Path:
    """Create an owner-only directory, refusing a symlink or file already there."""
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        if not stat.S_ISDIR(path.lstat().st_mode):
            raise MailError(f"not a real directory: {path}") from None
    return path


def mailbox_problem(repo: Repo) -> str:
    for name in MAILBOXES:
        box = repo.path / name
        if not box.is_dir() or box.is_symlink():
            return f"{name} is missing"
        try:
            if (box / ".gitignore").read_text(encoding="utf-8").strip() != "*":
                return f"{name}/.gitignore does not ignore everything"
        except OSError:
            return f"{name} has no .gitignore"
    return ""


def ensure_mailboxes(repo: Repo) -> bool:
    """Create the repository's mailboxes. Returns True when something was created or repaired."""
    if not mailbox_problem(repo):
        return False
    tracked = subprocess.run(
        ["git", "-C", str(repo.path), "ls-files", "--", *MAILBOXES],
        capture_output=True,
        text=True,
        check=False,
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    )
    if tracked.stdout.strip():
        raise MailError(f"{repo.name}: Git already tracks files under a mailbox name")
    for name in MAILBOXES:
        box = private_dir(repo.path / name)
        write_atomic(box / ".gitignore", "*\n", 0o600)
    return True


def write_atomic(path: Path, text: str, mode: int = 0o600) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(text)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path: Path, value: object) -> None:
    write_atomic(path, json.dumps(value, indent=2) + "\n")  # drafts stay in creation order


def read_json(path: Path) -> dict:
    with open_regular(path) as stream:
        value = json.loads(stream.read(4 << 20))
    if not isinstance(value, dict):
        raise MailError(f"not a JSON object: {path}")
    return value


def now_stamp(now: float) -> str:
    return datetime.datetime.fromtimestamp(now, datetime.UTC).isoformat(timespec="seconds")


def age_days(stamp: str, now: float) -> float:
    return (now - datetime.datetime.fromisoformat(stamp).timestamp()) / 86400


def open_regular(path: Path):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)
        raise OSError(f"not a regular file: {path}")
    return os.fdopen(descriptor, "rb")


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with open_regular(path) as stream:
        while chunk := stream.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def entries(path: Path, limit: int) -> Iterator[tuple[str, Path, os.stat_result]]:
    """(relative name, path, lstat) for a delivery and everything under it, in a stable order."""
    stack = [path]
    count = 0
    while stack:
        current = stack.pop()
        info = current.lstat()
        count += 1
        if count > limit:
            raise MailError(f"{path.name} has more than {limit} entries")
        yield ("" if current == path else current.relative_to(path).as_posix()), current, info
        if stat.S_ISDIR(info.st_mode):
            stack.extend(sorted(current.iterdir(), reverse=True))


def manifest(path: Path, limit: int, *, links: bool = True) -> dict[str, str]:
    """What a delivery holds: file digests, directories and (optionally) symlink targets."""
    found: dict[str, str] = {}
    for name, item, info in entries(path, limit):
        if stat.S_ISREG(info.st_mode):
            found[name] = "f:" + file_digest(item)
        elif stat.S_ISDIR(info.st_mode):
            found[name] = "d"
        elif stat.S_ISLNK(info.st_mode) and links:
            found[name] = "l:" + os.readlink(item)
    return found


def fingerprint(path: Path, limit: int) -> str:
    body = json.dumps(
        [path.name, manifest(path, limit, links=False)], sort_keys=True, ensure_ascii=True
    )
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def size_of(path: Path, limit: int) -> int:
    return sum(i.st_size for _, _, i in entries(path, limit) if stat.S_ISREG(i.st_mode))


def ignored_name(name: str) -> bool:
    return name.startswith((".", "~$")) or name.lower().endswith(PARTIAL_SUFFIXES)


def settled(path: Path, settings: Settings, now: float) -> bool:
    """True when nothing in the delivery changed lately and no partial upload remains.

    ``ctime`` is included because a copy that preserves an old modification time still moves it."""
    newest = 0.0
    for name, item, info in entries(path, settings.max_files):
        newest = max(newest, info.st_mtime, info.st_ctime)
        if name and item.name.lower().endswith(PARTIAL_SUFFIXES):
            return False
    return now - newest >= settings.settle_seconds


def copy_delivery(source: Path, target: Path, limit: int) -> None:
    """Copy regular files and folders only, owner-only, and verify the copy."""
    for name, item, info in entries(source, limit):
        destination = target / name if name else target
        if stat.S_ISDIR(info.st_mode):
            destination.mkdir(mode=0o700)
        elif stat.S_ISREG(info.st_mode):
            descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as out, open_regular(item) as stream:
                shutil.copyfileobj(stream, out)
    if manifest(source, limit, links=False) != manifest(target, limit, links=False):
        raise MailError(f"{source.name} changed while it was being copied")


def free_name(directory: Path, name: str) -> Path:
    """A path in ``directory`` for ``name`` that nothing occupies."""
    suffixes = "".join(Path(name).suffixes[-2:]) if is_archive(name) else Path(name).suffix
    stem = name[: len(name) - len(suffixes)] if suffixes else name
    candidate, number = directory / name, 1
    while os.path.lexists(candidate):
        number += 1
        candidate = directory / f"{stem}-{number}{suffixes}"
    return candidate


# ---------------------------------------------------------------------------
# Content excerpts for the model
# ---------------------------------------------------------------------------


def is_archive(name: str) -> bool:
    return name.lower().endswith((".zip", ".tar", ".tar.gz", ".tgz", ".tar.xz", ".tar.bz2"))


def _as_text(name: str, data: bytes) -> str:
    suffix = Path(name).suffix.lower()
    if suffix and suffix not in TEXT_SUFFIXES:
        return ""
    if b"\0" in data:
        return ""
    text = data.decode("utf-8", "replace")
    if text.count("�") > len(text) / 20:
        return ""
    return SECRET_VALUE.sub(lambda m: (m.group(3) or "") + "[redacted]", text)


def _docx_text(path: Path, limit: int) -> str:
    with zipfile.ZipFile(path) as archive, archive.open("word/document.xml") as member:
        xml = member.read(limit * 20).decode("utf-8", "replace")
    return re.sub(r"<[^>]+>", "", xml.replace("</w:p>", "\n"))


def _pdf_text(path: Path, limit: int) -> str:
    tool = shutil.which("pdftotext")
    if tool is None:
        return ""
    done = subprocess.run(
        [tool, "-l", "10", "-q", str(path), "-"], capture_output=True, timeout=60, check=False
    )
    return done.stdout[: limit * 4].decode("utf-8", "replace")


def _archive_members(path: Path, limit: int, chars: int) -> Iterator[tuple[str, int, str]]:
    """(name, size, excerpt) per archive member, read in memory and never extracted."""
    if path.name.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as archive:
            members = [m for m in archive.infolist() if not m.is_dir()][:limit]
            members.sort(key=lambda m: not README_FIRST.search(m.filename))
            for member in members:
                text = ""
                encrypted = member.flag_bits & 0x1
                if not encrypted and not SECRET_NAME.search(Path(member.filename).name):
                    with archive.open(member) as stream:
                        text = _as_text(member.filename, stream.read(chars))
                yield member.filename, member.file_size, text
        return
    with tarfile.open(path) as archive:
        count = 0
        for member in archive:
            if not member.isreg():
                continue
            count += 1
            if count > limit:
                return
            text = ""
            stream = None
            if not SECRET_NAME.search(Path(member.name).name):
                stream = archive.extractfile(member)
            if stream is not None:
                text = _as_text(member.name, stream.read(chars))
            yield member.name, member.size, text


def describe(path: Path, settings: Settings, budget: int) -> str:
    """A bounded listing of the delivery followed by text excerpts."""
    listing: list[str] = []
    excerpts: list[tuple[str, str]] = []
    files = [
        item
        for name, item, info in entries(path, settings.max_files)
        if stat.S_ISREG(info.st_mode)
        and not {".git", "node_modules", "__pycache__"} & set(name.split("/"))
    ]
    files.sort(key=lambda p: (not README_FIRST.search(p.name), len(p.parts), str(p)))
    for item in files:
        name = item.name if item == path else item.relative_to(path).as_posix()
        listing.append(f"{name} ({item.lstat().st_size} bytes)")
        if SECRET_NAME.search(item.name):
            continue
        chars = settings.max_file_chars
        try:
            if is_archive(item.name):
                for member, size, text in _archive_members(item, 200, chars):
                    listing.append(f"{name}!{member} ({size} bytes)")
                    if text.strip():
                        excerpts.append((f"{name}!{member}", text))
                continue
            if item.suffix.lower() in {".docx", ".pdf"}:
                reader = _docx_text if item.suffix.lower() == ".docx" else _pdf_text
                text = _as_text("extracted.txt", reader(item, chars).encode())
            else:
                with open_regular(item) as stream:
                    text = _as_text(item.name, stream.read(chars))
        except Exception as exc:  # a damaged delivery is still listed and triaged by name
            listing.append(f"{name}: unreadable ({type(exc).__name__})")
            continue
        if text.strip():
            excerpts.append((name, text))
    body = ["FILES:", *listing[:100]]
    if len(listing) > 100:
        body.append(f"... and {len(listing) - 100} more")
    remaining = budget
    for name, text in excerpts:
        if remaining <= 0:
            break
        piece = text[: min(remaining, settings.max_file_chars)]
        body.append(f"\n--- {name} ---\n{piece}")
        remaining -= len(piece)
    return "\n".join(body)


def clean(value: object, limit: int) -> str:
    """One line of plain text: no markup that could restructure a backlog or hide content."""
    text = "".join(c if c.isprintable() else " " for c in str(value or ""))
    text = re.sub(r"[<>`*\[\]|]", "", text)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def slug(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")[:48].strip("-")


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------


Model = Callable[[Settings, str, str, dict], dict]


def ask_model(settings: Settings, system: str, prompt: str, schema: dict) -> dict:
    """One structured answer from the host-local model, at batch priority."""
    body = {
        "model": settings.model,
        "stream": False,
        "think": False,
        "format": schema,
        "options": {"temperature": 0, "num_ctx": settings.context_tokens},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }
    request = Request(
        settings.ollama_url.rstrip("/") + "/api/chat",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-ECU-Priority": "batch"},
    )
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=settings.model_timeout) as reply:
            envelope = json.load(reply)
    except HTTPError as exc:
        if exc.code in {429, 502, 503, 504}:
            raise Deferred(f"model service is busy (HTTP {exc.code})") from exc
        raise MailError(f"model request failed (HTTP {exc.code})") from exc
    except (URLError, OSError) as exc:
        raise Deferred(f"model service is unavailable ({exc})") from exc
    try:
        answer = json.loads(envelope["message"]["content"])
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise BadAnswer("the model did not return JSON") from exc
    if not isinstance(answer, dict):
        raise BadAnswer("the model answer is not an object")
    return answer


class ToCode:
    """The Clockwork To Code JSON API (a same-session CSRF token guards writes)."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.opener = build_opener(
            ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        self.token = ""

    def _call(self, path: str, payload: dict | None = None) -> dict:
        headers = {"Content-Type": "application/json"}
        if payload is not None:
            headers["X-CSRF-Token"] = self.token
        data = None if payload is None else json.dumps(payload).encode()
        request = Request(self.base_url + path, data=data, headers=headers)
        with self.opener.open(request, timeout=30) as reply:
            return json.load(reply)

    def items(self) -> list[tuple[str, dict]]:
        """Every (group, item) on the list."""
        reply = self._call("/api/code")
        self.token = str(reply.get("csrf_token", ""))
        categories = reply["data"]["categories"]
        self.categories = {c["name"].lower() for c in categories}
        return [(c["name"], item) for c in categories for item in c["items"]]

    def add(
        self, group: str, repo: str, title: str, priority: str, *, requires_human: bool
    ) -> None:
        """Add one item; an item that is already listed counts as added."""
        if not self.token:
            self.items()
        if group.lower() not in self.categories:
            self._call("/api/code/add-category", {"category": group})
            self.categories.add(group.lower())
        payload = {"category": group, "repo": repo, "item": title, "priority": priority}
        if requires_human:
            payload["requires_human"] = "yes"
        try:
            self._call("/api/code/add-item", payload)
        except HTTPError as exc:
            if exc.code != 409:
                raise

    def _change(self, action: str, group: str, item: dict, **extra: str) -> None:
        if not self.token:
            self.items()
        self._call(
            f"/api/code/{action}",
            {"category": group, "repo": item.get("repo", ""), "item": item["title"], **extra},
        )

    def hold(self, group: str, item: dict) -> None:
        self._change("update-item", group, item, requires_human="yes")

    def delete(self, group: str, item: dict) -> None:
        self._change("delete-item", group, item)
