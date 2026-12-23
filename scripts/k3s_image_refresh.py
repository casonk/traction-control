#!/usr/bin/env python3
"""Keep the portfolio's own K3s images current: rebuild when something upstream moved, verify, then promote.

    k3s_image_refresh.py check   [--only NAME]            # report what is out of date; changes nothing in the cluster
    k3s_image_refresh.py refresh [--only NAME] [--force]  # rebuild, verify and roll out what is out of date

An image is managed when a repository's ``deploy/k3s/build-image.sh`` builds it with ``podman build`` from a
Containerfile and the in-cluster registry holds it. For each one:

1. **Check.** Pull the base image and compare its layers with the running image's; ask apt (or apk) inside the
   image what it would upgrade; ask pip, in every interpreter, what is outdated. Anything a rebuild could not
   update last time (a pinned or constrained package) is remembered and does not trigger another rebuild. A
   check that cannot run is an error, never "up to date".
2. **Build** from a clean clone of the application code the running image holds: the commit on the default
   branch whose files match the image's, with the current build recipe (``deploy/k3s/``), a freshly pulled base
   and no layer cache. OS packages and pip itself, where the recipe leaves them behind, are then upgraded in one
   more layer. The push is stubbed out, so nothing reaches the registry yet.
3. **Verify the candidate.** The application's files must be identical to the running image's, so a refresh can
   never ship code nobody deployed; everything that worked in the old image (imports, ``pip check``, the entry
   point, ffmpeg, tesseract) must work in the new one; and the repository's ``deploy/k3s/verify-image.sh``, when
   it has one, must pass on the candidate. ``deploy/k3s/verify.sh`` must pass **before** promotion too: a
   deployment that cannot be verified is left alone.
4. **Promote** the candidate to the live tag, restart the Deployments that use it (CronJobs pull it on their
   next run), and run ``verify.sh`` again. On failure the previous image is pushed back and restarted.

A candidate that failed is not rebuilt until something else changes. ``--force`` retries it, and also rebuilds
for updates a previous rebuild could not apply. Failures, rollbacks,
held images and check errors are sent once each through shock-relay; success is only logged. Images the cluster
runs that no build script produces, and third-party images, are listed or left alone: this tool never edits them.

Exit status: 0 when nothing failed (held images included), 1 when a check, build, promotion or rollback failed.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import job_guard_notify as notify  # noqa: E402

REGISTRY = "10.43.0.50:5000"  # how the host reaches the in-cluster registry
HISTORY = 300  # commits searched for the one the running image holds
CLUSTER_PREFIX = "localhost:5000/"  # how pods name the same images
DEFAULT_STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "traction-control"
STATE_FILE = "k3s-image-refresh.json"
MANIFEST_TYPES = (
    "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json, "
    "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json"
)

# Run inside an image, as root with network: one "apt|apk NAME VERSION" line per package a rebuild could update.
OS_UPGRADES = r"""
set -eu
if command -v apt-get >/dev/null 2>&1; then
  apt-get update -qq >&2
  listing="$(apt-get -s -o Debug::NoLocking=1 upgrade)"
  printf '%s\n' "$listing" | sed -n 's/^Inst \([^ ]*\) .*(\([^ )]*\).*/apt \1 \2/p'
elif command -v apk >/dev/null 2>&1; then
  apk update -q >&2
  listing="$(apk list -u 2>/dev/null)"
  printf '%s\n' "$listing" | sed -n 's/^\(.*\)-\([0-9][^ ]*-r[0-9]*\) .*/apk \1 \2/p'
fi
echo checked
"""

# The layer added when the repository's own recipe leaves OS packages behind (most never upgrade the base).
OS_UPGRADE_LAYER = {
    "apt": "apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade && rm -rf /var/lib/apt/lists/*",
    "apk": "apk upgrade --no-cache",
}

# The same layer upgrades pip in an interpreter where it is behind. A distribution-managed interpreter is skipped.
PIP_SELF_UPGRADE = (
    'if {python} -c "import os,sys,sysconfig; sys.exit(sys.prefix == sys.base_prefix and '
    "os.path.exists(os.path.join(sysconfig.get_path('stdlib'), 'EXTERNALLY-MANAGED')))\"; "
    "then {python} -m pip install --no-cache-dir --disable-pip-version-check pip=={version}; fi"
)

# Run inside an image: every Python interpreter's outdated packages, as JSON.
PIP_OUTDATED = r"""
import glob, json, subprocess, sys
pythons = [sys.executable] + sorted(glob.glob("/opt/*/bin/python") + glob.glob("/opt/*/*/bin/python"))
found = {}
for python in pythons:
    if subprocess.run([python, "-c", "import pip"], capture_output=True).returncode != 0:
        continue  # no pip in this interpreter, so there is nothing it could report
    done = subprocess.run([python, "-m", "pip", "list", "--outdated", "--format=json",
                           "--disable-pip-version-check", "--no-cache-dir"], capture_output=True, text=True)
    if done.returncode != 0:
        sys.exit(f"pip list failed for {python}: {done.stderr.strip()[-400:]}")
    found[python] = {p["name"]: p["latest_version"] for p in json.loads(done.stdout)}
print(json.dumps(found))
"""

# Run inside an image with no network: what its application files are, and what works. Takes, as a JSON argument,
# the entry point with its command and the folders the Containerfile copies the application into.
PROBE = r"""
import glob, hashlib, importlib.metadata as metadata, json, os, shutil, subprocess, sys
request = json.loads(sys.argv[1])
command, roots = request["command"], request["roots"]
files, checks = {}, {}
def digest(path):  # git's blob id, so the files can be looked up in the repository's history
    with open(path, "rb") as stream:
        data = stream.read()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
def walk(top):
    if os.path.isfile(top):
        yield top
    for folder, dirs, names in os.walk(top):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "build") and not d.endswith(".egg-info")]
        yield from (os.path.join(folder, name) for name in names)
for top in roots:
    for path in walk(top):
        if os.path.isfile(path) and not path.endswith(".pyc"):
            files[path] = digest(path)
local = set()
for dist in metadata.distributions():
    try:
        origin = json.loads(dist.read_text("direct_url.json") or "{}")
    except ValueError:
        origin = {}
    if "dir_info" not in origin:
        continue
    for entry in dist.files or []:
        if str(entry).endswith(".py"):
            path = str(entry.locate())
            if os.path.isfile(path):
                files["installed:" + str(entry)] = digest(path)
                local.add(str(entry).split("/")[0].removesuffix(".py"))
if "-m" in command[:-1]:
    local.add(command[command.index("-m") + 1])
def works(*args):
    return subprocess.run(list(args), capture_output=True).returncode == 0
for module in sorted(local):
    if module.isidentifier() or all(part.isidentifier() for part in module.split(".")):
        checks[f"import {module}"] = works(sys.executable, "-c", f"import {module}")
for path in sorted(p for p in files if p.endswith(".py") and not p.startswith("installed:")):
    checks[f"compile {path}"] = works(sys.executable, "-c",
        "import sys; compile(open(sys.argv[1], 'rb').read(), sys.argv[1], 'exec')", path)
pythons = [sys.executable] + sorted(glob.glob("/opt/*/bin/python") + glob.glob("/opt/*/*/bin/python"))
for python in pythons:
    checks[f"pip check ({python})"] = works(python, "-m", "pip", "check")
if command:
    checks[f"entry point {command[0]}"] = bool(shutil.which(command[0]))
    for argument in command[1:]:
        if argument.startswith(tuple(root + "/" for root in roots)):
            checks[f"entry file {argument}"] = os.path.isfile(argument)
for tool in ("ffmpeg", "ffprobe", "tesseract"):
    if shutil.which(tool):
        checks[f"{tool} runs"] = works(tool, "-version" if tool != "tesseract" else "--version")
print(json.dumps({"files": files, "checks": checks}))
"""


class RefreshError(RuntimeError):
    """A step that could not be completed; the message says which."""


@dataclass(frozen=True)
class Image:
    """One image a repository builds."""

    name: str
    tag: str
    repo: Path
    containerfile: Path | None  # None: built some other way, so it is only reported
    siblings: tuple[tuple[str, str], ...] = ()  # (environment variable, sibling repository folder)

    @property
    def ref(self) -> str:
        return f"{REGISTRY}/{self.name}:{self.tag}"

    @property
    def local(self) -> str:
        return f"localhost/{self.name}:{self.tag}"

    @property
    def previous(self) -> str:
        return f"localhost/{self.name}:previous"

    @property
    def cluster_ref(self) -> str:
        return f"{CLUSTER_PREFIX}{self.name}:{self.tag}"

    def hook(self, script: str) -> Path | None:
        path = self.repo / "deploy" / "k3s" / script
        return path if path.is_file() else None


@dataclass
class Outcome:
    name: str
    status: str  # current | outdated | refreshed | held | failed | rolled-back | skipped | unmanaged | error
    detail: str = ""
    plan: str = field(default="", repr=False)


Runner = Callable[..., subprocess.CompletedProcess]

# Git exports these to hooks, and they override `git -C <dir>`: inherited, a checkout here would act on that repository.
GIT_REPOSITORY_VARIABLES = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE",
    "GIT_PREFIX",
)


def run_command(
    command: list[str], *, env: Mapping[str, str] | None = None, timeout: float = 600, cwd: Path | None = None
) -> subprocess.CompletedProcess:
    inherited = {key: value for key, value in os.environ.items() if key not in GIT_REPOSITORY_VARIABLES}
    try:
        return subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False, cwd=cwd,
            env={**inherited, **(env or {})},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return subprocess.CompletedProcess(command, 127, "", str(exc))


def registry_has(ref: str) -> bool:
    """Whether the registry holds ``ref`` (host:port/name:tag). Raises when it cannot be asked."""
    host, _, rest = ref.partition("/")
    name, _, tag = rest.rpartition(":")
    request = urllib.request.Request(
        f"http://{host}/v2/{name}/manifests/{tag}", method="HEAD", headers={"Accept": MANIFEST_TYPES}
    )
    try:
        with urllib.request.urlopen(request, timeout=15):
            return True
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise RefreshError(f"registry answered {exc.code} for {ref}") from exc
    except OSError as exc:
        raise RefreshError(f"cannot reach the registry at {host}: {exc}") from exc


def parse_time(stamp: str) -> float:
    """Seconds since the epoch for an image's creation time (RFC 3339, any fraction length, UTC or offset)."""
    trimmed = re.sub(r"\.\d+", "", stamp).replace("Z", "+00:00")
    return datetime.datetime.fromisoformat(trimmed).timestamp()


# ---- discovery -----------------------------------------------------------------------------------------------


def parse_build_script(path: Path) -> Image | None:
    """The image a build script produces, or None when it names no ``IMAGE``."""
    text = path.read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    named = re.search(r'^IMAGE="localhost/([a-z0-9._/-]+):([\w.-]+)"', code, flags=re.M)
    if not named:
        return None
    repo = path.parents[2]
    containerfile = None
    # $HERE is the script's folder, $REPO the repository: a recipe may keep its Containerfile with its other users.
    copied = re.search(r'cp "\$(HERE|REPO)/([\w./-]+)" "\$WORK/Containerfile"', code)
    if copied and re.search(r"^\s*podman build ", code, flags=re.M):
        folder = repo / "deploy" / "k3s" if copied.group(1) == "HERE" else repo
        containerfile = folder / copied.group(2)
    siblings = tuple(
        (variable, folder)
        for variable, folder in re.findall(r"\$\{([A-Z_]+_DIR):-\$\w+/\.\./([\w.-]+)\}", code)
        if variable != "CREW_CHIEF_DIR"
    )
    return Image(named.group(1), named.group(2), repo, containerfile, siblings)


def discover(root: Path) -> list[Image]:
    """Every image built by a repository under ``root`` (root/<repo> or root/<category>/<repo>)."""
    found: dict[str, Image] = {}
    for pattern in ("*/deploy/k3s/build-image.sh", "*/*/deploy/k3s/build-image.sh"):
        for script in sorted(root.glob(pattern)):
            if "archive-repos" in script.parts:
                continue
            image = parse_build_script(script)
            if image:
                found.setdefault(image.name, image)
    return [found[name] for name in sorted(found)]


def base_reference(containerfile: Path) -> str:
    """The registry image the final stage starts from."""
    stages: dict[str, str] = {}
    defaults: dict[str, str] = {}  # ARG defaults declared before the first FROM, the ones a FROM can use
    last = ""
    for line in containerfile.read_text(encoding="utf-8").splitlines():
        argument = re.match(r"\s*ARG\s+([A-Za-z_]\w*)=([^\s\"'$]+)\s*$", line, flags=re.I)
        if argument and not last:
            defaults[argument.group(1)] = argument.group(2)
        match = re.match(r"\s*FROM\s+(?:--platform=\S+\s+)?(\S+)(?:\s+AS\s+(\S+))?", line, flags=re.I)
        if not match:
            continue
        reference, alias = match.group(1), match.group(2)
        reference = re.sub(
            r"\$\{(\w+)\}|\$(\w+)", lambda m: defaults.get(m.group(1) or m.group(2), m.group(0)), reference
        )
        last = stages.get(reference, reference)
        if alias:
            stages[alias] = last
    if not last or "$" in last or last == "scratch":
        raise RefreshError(f"{containerfile}: cannot tell which base image the final stage uses")
    return last


def copies_application(containerfile: Path) -> bool:
    """Whether the recipe puts any file of its own into the image. A tool image only installs packages."""
    return bool(re.search(r"^\s*(COPY|ADD)\s", containerfile.read_text(encoding="utf-8"), flags=re.I | re.M))


def application_roots(containerfile: Path) -> list[str]:
    """/app plus every absolute folder or file the Containerfile copies something into."""
    roots = {"/app"}
    for line in containerfile.read_text(encoding="utf-8").splitlines():
        words = line.split()
        if len(words) >= 3 and words[0].upper() == "COPY" and not any(w.startswith("--from") for w in words):
            target = words[-1].strip('"[],')
            if target.startswith("/") and target != "/":
                roots.add(target.rstrip("/"))
    return sorted(roots)


# verify.sh runs this many times, this far apart, before a fresh rollout is judged broken.
VERIFY_ATTEMPTS = 4
VERIFY_PAUSE_SECONDS = 20

# ---- the refresher -------------------------------------------------------------------------------------------


class Refresher:
    def __init__(
        self,
        state_dir: Path = DEFAULT_STATE,
        runner: Runner = run_command,
        has_image: Callable[[str], bool] = registry_has,
        log: Callable[[str], None] = print,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.state_dir, self.run, self.has_image, self.log = state_dir, runner, has_image, log
        self.sleep = sleep

    # ---- state ----

    def load_state(self) -> dict[str, Any]:
        path = self.state_dir / STATE_FILE
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}

    def save_state(self, state: Mapping[str, Any]) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_dir / (STATE_FILE + ".tmp")
        tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self.state_dir / STATE_FILE)

    # ---- podman and git ----

    def must(self, command: list[str], what: str, **kwargs: Any) -> str:
        done = self.run(command, **kwargs)
        if done.returncode != 0:
            tail = (done.stderr or done.stdout or "").strip()[-1500:]
            raise RefreshError(f"{what} failed: {tail or f'exit {done.returncode}'}")
        return done.stdout

    def inspect(self, ref: str) -> dict[str, Any]:
        return json.loads(self.must(["podman", "image", "inspect", ref], f"inspecting {ref}"))[0]

    def pull(self, ref: str) -> None:
        tls = ["--tls-verify=false"] if ref.startswith(REGISTRY) else []
        self.must(["podman", "pull", "-q", *tls, ref], f"pulling {ref}", timeout=1800)

    def push(self, source: str, ref: str) -> None:
        self.must(["podman", "tag", source, ref], f"tagging {ref}")
        self.must(["podman", "push", "-q", "--tls-verify=false", ref], f"pushing {ref}", timeout=3600)

    # ---- check ----

    def outdated(self, image: Image) -> tuple[list[str], list[str], list[str]]:
        """(packages a rebuild might update, base layers now, running layers)."""
        assert image.containerfile is not None
        base = base_reference(image.containerfile)
        self.pull(base)
        self.pull(image.ref)
        base_layers = self.inspect(base)["RootFS"]["Layers"]
        layers = self.inspect(image.ref)["RootFS"]["Layers"]
        packages = self.os_upgrades(image.ref)
        pip = self.pip_outdated(image.ref)
        packages += [f"pip {python} {name} {latest}" for python, found in pip.items() for name, latest in found.items()]
        return sorted(packages), base_layers, layers

    def plan(self, image: Image, record: Mapping[str, Any], *, force: bool = False) -> tuple[str, str]:
        """(why a rebuild is needed, an id for that reason); both empty when the image is current."""
        packages, base_layers, layers = self.outdated(image)
        moved = layers[: len(base_layers)] != base_layers
        residual = set() if force else set(record.get("residual", []))
        actionable = [p for p in packages if p not in residual]
        if not moved and not actionable:
            return "", ""
        reasons = ["the base image moved"] if moved else []
        if actionable:
            names = [p.split()[-2] for p in actionable]
            shown = ", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")
            reasons.append(f"{len(actionable)} package update(s): {shown}")
        identity = json.dumps([base_layers if moved else [], actionable])
        return "; ".join(reasons), hashlib.sha256(identity.encode()).hexdigest()[:16]

    # ---- build ----

    def default_branch(self, repo: Path) -> str:
        head = self.run(["git", "-C", str(repo), "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD"])
        return head.stdout.strip().removeprefix("origin/") if head.returncode == 0 else "main"

    def deployed_revision(self, repo: Path, blobs: set[str], created: float) -> tuple[str, str]:
        """(commit holding the most of the image's files, head of the default branch).

        Among equal matches, the newest commit made before the image wins, else the oldest after it: an image
        is often built from a branch that is merged a little later.
        """
        branch = self.default_branch(repo)
        log = self.must(
            ["git", "-C", str(repo), "log", "--first-parent", f"-n{HISTORY}", "--format=%H %ct", branch],
            f"reading the history of {repo.name}",
        ).split("\n")
        commits = [(sha, float(stamp)) for sha, stamp in (line.split() for line in log if line.strip())]
        scored = []
        for sha, stamp in commits:
            tree = self.must(
                ["git", "-C", str(repo), "ls-tree", "-r", "--format=%(objectname)", sha],
                f"listing {repo.name} at {sha[:12]}",
            )
            scored.append(((len(blobs.intersection(tree.split())), stamp <= created, -abs(stamp - created)), sha))
        if not scored or max(scored)[0][0] == 0:
            raise RefreshError(f"no commit on {repo.name}'s {branch} holds any of the running image's files")
        return max(scored)[1], commits[0][0]

    def clone(self, repo: Path, revision: str, into: Path) -> Path:
        self.must(["git", "clone", "-q", "--shared", "--no-checkout", str(repo), str(into)], f"cloning {repo.name}")
        self.must(["git", "-C", str(into), "checkout", "-q", "--detach", revision], f"checking out {revision[:12]}")
        return into

    def build(self, image: Image, files: Mapping[str, str], work: Path) -> tuple[str, str]:
        """Build a candidate under the local tag from a clean clone; returns (image id, revision)."""
        running = self.inspect(image.ref)
        created = parse_time(running["Created"])
        blobs = set(files.values())
        assert image.containerfile is not None
        if blobs or copies_application(image.containerfile):
            revision, head = self.deployed_revision(image.repo, blobs, created)
        else:  # no application code to match: today's recipe is all there is
            revision = head = self.must(
                ["git", "-C", str(image.repo), "rev-parse", self.default_branch(image.repo)],
                f"reading the head of {image.repo.name}",
            ).strip()
        clone = self.clone(image.repo, revision, work / image.repo.name)
        # The application as deployed, built by today's recipe.
        self.must(["git", "-C", str(clone), "checkout", "-q", head, "--", "deploy/k3s"], "taking the current recipe")
        stub = work / "no-push" / "deploy" / "k3s" / "push-image.sh"
        stub.parent.mkdir(parents=True)
        stub.write_text("#!/bin/sh\necho 'candidate: not pushed'\n", encoding="utf-8")
        stub.chmod(0o755)
        own = clone / "deploy" / "k3s" / "push-image.sh"
        if own.is_file():  # the repository that holds the push helper calls its own copy
            shutil.copy(stub, own)
        env = {"CREW_CHIEF_DIR": str(work / "no-push"), "BUILDAH_LAYERS": "false", "ALLOW_DIRTY": ""}
        for variable, folder in image.siblings:
            sibling = image.repo.parent / folder
            wanted, _head = self.deployed_revision(sibling, blobs, created)
            env[variable] = str(self.clone(sibling, wanted, work / folder))
        self.must(
            ["bash", str(clone / "deploy" / "k3s" / "build-image.sh")],
            f"building from {revision[:12]}", env=env, timeout=7200,
        )
        if self.inspect(image.local)["Id"] == running["Id"]:
            raise RefreshError("the build produced the image that is already running")
        self.upgrade_leftovers(image, work)
        return self.inspect(image.local)["Id"], revision

    def os_upgrades(self, ref: str) -> list[str]:
        listing = self.must(
            ["podman", "run", "--rm", "--user", "0", "--entrypoint", "sh", ref, "-c", OS_UPGRADES],
            "asking the package manager for upgrades",
            timeout=900,
        ).split("\n")
        if "checked" not in listing:
            raise RefreshError("the package upgrade check did not finish")
        return [line.strip() for line in listing if line.startswith(("apt ", "apk "))]

    def pip_outdated(self, ref: str) -> dict[str, dict[str, str]]:
        """Interpreter -> outdated package -> latest version, as pip inside the image reports it."""
        return json.loads(
            self.must(
                ["podman", "run", "--rm", "--user", "0", "--entrypoint", "python3", ref, "-c", PIP_OUTDATED],
                "asking pip for outdated packages",
                timeout=900,
            )
        )

    def upgrade_leftovers(self, image: Image, work: Path) -> None:
        """Add one layer for what the repository's recipe leaves behind: OS packages (most never upgrade the base)
        and pip itself."""
        steps = []
        left = self.os_upgrades(image.local)
        if left:
            steps.append(OS_UPGRADE_LAYER[left[0].split()[0]])
        for python, found in sorted(self.pip_outdated(image.local).items()):
            if "pip" in found:
                steps.append(PIP_SELF_UPGRADE.format(python=shlex.quote(python), version=shlex.quote(found["pip"])))
        if not steps:
            return
        user = (self.inspect(image.local).get("Config") or {}).get("User") or "0"
        folder = work / "os-upgrade"
        folder.mkdir()
        (folder / "Containerfile").write_text(
            f"FROM {image.local}\nUSER 0\nRUN {' && '.join(steps)}\nUSER {user}\n",
            encoding="utf-8",
        )
        self.must(
            ["podman", "build", "--pull=never", "--layers=false", "-t", image.local, str(folder)],
            "upgrading what the recipe left behind", timeout=1800,
        )

    # ---- verify ----

    def probe(self, image: Image, ref: str) -> dict[str, Any]:
        assert image.containerfile is not None
        config = self.inspect(ref).get("Config") or {}
        request = {
            "command": [*(config.get("Entrypoint") or []), *(config.get("Cmd") or [])],
            "roots": application_roots(image.containerfile),
        }
        out = self.must(
            ["podman", "run", "--rm", "--network", "none", "--entrypoint", "python3", ref,
             "-c", PROBE, json.dumps(request)],
            f"probing {ref}", timeout=900,
        )
        found = json.loads(out)
        if not found["files"] and copies_application(image.containerfile):
            raise RefreshError(f"found no application files in {ref}, so a rebuild could not be checked")
        return found

    def compare(self, image: Image, old: Mapping[str, Any]) -> tuple[str, str]:
        """('' , '') when the candidate matches the running image's probe ``old``, else (status, why)."""
        new = self.probe(image, image.local)
        changed = sorted(
            path for path in old["files"].keys() | new["files"].keys()
            if old["files"].get(path) != new["files"].get(path)
        )
        if changed:
            return "held", (
                "the application files would change, so the running image was not built from the commit this "
                f"tool rebuilt; deploy it by hand once. Differs: {', '.join(changed[:5])}"
                + (f" and {len(changed) - 5} more" if len(changed) > 5 else "")
            )
        broken = sorted(name for name, ok in old["checks"].items() if ok and not new["checks"].get(name))
        if broken:
            return "failed", f"worked in the running image but not in the candidate: {', '.join(broken[:8])}"
        return "", ""

    def hook(self, image: Image, script: str, *args: str) -> str | None:
        """Run a repository's verification script; the error text, or None when it passed or does not exist."""
        path = image.hook(script)
        if path is None:
            return None
        done = self.run(["bash", str(path), *args], timeout=8 * 3600, cwd=image.repo)
        if done.returncode == 0:
            return None
        return (done.stdout + done.stderr).strip()[-1200:] or f"exit {done.returncode}"

    # ---- promote ----

    def deployments(self, image: Image) -> list[tuple[str, str]]:
        out = self.must(["kubectl", "get", "deploy", "-A", "-o", "json"], "listing deployments", env=kube_env())
        found = []
        for item in json.loads(out)["items"]:
            pod = item["spec"]["template"]["spec"]
            if any(c.get("image") == image.cluster_ref for c in pod.get("containers", [])):
                found.append((item["metadata"]["namespace"], item["metadata"]["name"]))
        return found

    def roll(self, image: Image) -> None:
        for namespace, name in self.deployments(image):
            for verb, extra in (("restart", []), ("status", ["--timeout=600s"])):
                self.must(
                    ["kubectl", "-n", namespace, "rollout", verb, f"deploy/{name}", *extra],
                    f"rollout {verb} of {namespace}/{name}", env=kube_env(), timeout=660,
                )

    def verify_rolled(self, image: Image) -> str | None:
        """``verify.sh`` just after a rollout, when the service may not be routed to the new pod yet."""
        for attempt in range(1, VERIFY_ATTEMPTS + 1):
            problem = self.hook(image, "verify.sh")
            if problem is None or attempt == VERIFY_ATTEMPTS:
                return problem
            self.log(f"{image.name}: verify.sh failed after the rollout; trying again in {VERIFY_PAUSE_SECONDS}s")
            self.sleep(VERIFY_PAUSE_SECONDS)
        return None

    def promote(self, image: Image) -> tuple[str, str]:
        """Push the candidate live; on any failure put the previous image back."""
        try:
            self.push(image.local, image.ref)
            self.roll(image)
            problem = self.verify_rolled(image)
            if problem is None:
                return "refreshed", ""
            raise RefreshError(f"verify.sh failed after promotion: {problem}")
        except RefreshError as failure:
            try:
                self.push(image.previous, image.ref)
                self.must(["podman", "tag", image.previous, image.local], "restoring the local tag")
                self.roll(image)
                problem = self.verify_rolled(image)
            except RefreshError as worse:
                return "failed", f"{failure}\nROLLBACK FAILED, check this by hand: {worse}"
            note = "the previous image is back and verifies" if problem is None else (
                f"the previous image is back but verify.sh still fails: {problem}"
            )
            return "rolled-back", f"{failure}\n{note}"

    # ---- one image ----

    def process(self, image: Image, state: dict[str, Any], *, apply: bool, force: bool) -> Outcome:
        if image.containerfile is None or not image.containerfile.is_file():
            return Outcome(image.name, "unmanaged", f"{image.repo.name} builds it some other way; update it by hand")
        record = state.setdefault(image.name, {})
        reason, plan = self.plan(image, record, force=force)
        if not reason:
            return Outcome(image.name, "current")
        if not apply:
            return Outcome(image.name, "outdated", reason, plan)
        if record.get("failed") == plan and not force:
            return Outcome(image.name, "skipped", f"this candidate already failed (--force retries): {reason}", plan)

        def give_up(status: str, why: str) -> Outcome:
            record["failed"] = plan
            return Outcome(image.name, status, f"{reason}\n{why}", plan)

        # A deployment that does not verify now cannot tell us whether the new image is good.
        problem = self.hook(image, "verify.sh")
        if problem is not None:
            return Outcome(image.name, "held", f"{reason}\nverify.sh fails on the running deployment: {problem}", plan)
        running = self.inspect(image.ref)["Id"]
        self.must(["podman", "tag", image.ref, image.previous], "keeping the running image")
        try:
            old = self.probe(image, image.ref)
            with tempfile.TemporaryDirectory(prefix="k3s-refresh-") as work:
                _candidate, revision = self.build(image, old["files"], Path(work))
            status, why = self.compare(image, old)
            if not status and image.hook("verify-image.sh"):
                self.push(image.local, f"{REGISTRY}/{image.name}:candidate")
                problem = self.hook(image, "verify-image.sh", f"{CLUSTER_PREFIX}{image.name}:candidate")
                if problem is not None:
                    status, why = "failed", f"verify-image.sh rejected the candidate: {problem}"
        except RefreshError as exc:
            status, why = "failed", str(exc)
        if status:
            self.run(["podman", "tag", image.previous, image.local])  # the local tag means "what is deployed"
            return give_up(status, why)
        status, why = self.promote(image)
        if status != "refreshed":
            return give_up(status, why)
        record.pop("failed", None)
        record["built"] = {"id": self.inspect(image.local)["Id"], "revision": revision, "at": time.time()}
        record["replaced"] = running
        try:
            record["residual"] = self.outdated(image)[0]
        except RefreshError as exc:
            return Outcome(image.name, "refreshed", f"{reason}\nwarning: could not re-check it: {exc}", plan)
        return Outcome(image.name, "refreshed", reason, plan)

    def refresh(self, images: list[Image], *, apply: bool, force: bool = False) -> list[Outcome]:
        state = self.load_state()
        outcomes = []
        for image in images:
            try:
                if not self.has_image(image.ref):
                    continue  # built by a repository but not deployed on this machine
                outcome = self.process(image, state, apply=apply, force=force)
            except (RefreshError, OSError, ValueError, KeyError) as exc:
                outcome = Outcome(image.name, "error", f"{type(exc).__name__}: {exc}")
            self.log(f"{outcome.name}: {outcome.status}" + (f" — {outcome.detail}" if outcome.detail else ""))
            outcomes.append(outcome)
            if apply:
                self.save_state(state)
        return outcomes

    def unmanaged(self, images: list[Image]) -> list[str]:
        """Cluster images from the local registry that no build script produces."""
        done = self.run(
            ["kubectl", "get", "deploy,cronjob", "-A", "-o", "jsonpath={..image}"], env=kube_env()
        )
        if done.returncode != 0:
            raise RefreshError(f"cannot list cluster images: {done.stderr.strip()}")
        known = {image.cluster_ref for image in images}
        return sorted({ref for ref in done.stdout.split() if ref.startswith(CLUSTER_PREFIX)} - known)


def kube_env() -> dict[str, str]:
    return {"KUBECONFIG": os.environ.get("KUBECONFIG") or str(Path.home() / ".kube" / "k3s.yaml")}


# ---- alerts --------------------------------------------------------------------------------------------------

NEEDS_A_HUMAN = ("failed", "rolled-back", "held", "error")


def new_problems(outcomes: list[Outcome], state: Mapping[str, Any]) -> tuple[list[Outcome], dict[str, str]]:
    """Problems not yet reported, and what to remember once they are."""
    sent = dict(state.get("_alerted", {}))
    fresh = []
    for outcome in outcomes:
        if outcome.status not in NEEDS_A_HUMAN:
            if outcome.status in ("current", "refreshed"):
                sent.pop(outcome.name, None)
            continue
        # One alert per distinct failed plan; errors without a plan are told apart by their text.
        identity = f"{outcome.status}:{outcome.plan or re.sub(r'[0-9a-f]{12,}|[0-9]+', '#', outcome.detail)[:200]}"
        if sent.get(outcome.name) != identity:
            fresh.append(outcome)
            sent[outcome.name] = identity
    return fresh, sent


def alert_routes(environ: Mapping[str, str]) -> list[notify.Route]:
    """K3S_IMAGE_NOTIFY_* targets, or the job guard's when none are set."""
    for prefix in ("K3S_IMAGE_NOTIFY", "JOB_GUARD_NOTIFY"):
        routes = [
            notify.Route(channel, environ[f"{prefix}_{channel.upper()}_TARGET"],
                         environ.get(f"{prefix}_{channel.upper()}_CONFIG"))
            for channel in notify.CHANNELS
            if environ.get(f"{prefix}_{channel.upper()}_TARGET")
        ]
        if routes:
            return routes
    return []


def send_alerts(
    refresher: Refresher,
    outcomes: list[Outcome],
    environ: Mapping[str, str],
    sender: Callable[..., str | None] = notify.send,
) -> None:
    state = refresher.load_state()
    fresh, sent = new_problems(outcomes, state)
    if fresh:
        routes = alert_routes(environ)
        body = "\n\n".join(f"{o.name}: {o.status}\n{o.detail[:900]}" for o in fresh)
        delivered = 0
        for route in routes:
            error = sender(notify.shock_relay_root(), route, "K3s image refresh needs attention", body)
            refresher.log(f"alert via {route.service}: " + ("sent" if error is None else f"FAILED ({error})"))
            delivered += error is None
        if not delivered:
            refresher.log("no alert was delivered; it will be retried on the next run")
            return
    state["_alerted"] = sent
    refresher.save_state(state)


@contextlib.contextmanager
def single_instance(state_dir: Path):
    state_dir.mkdir(parents=True, exist_ok=True)
    with open(state_dir / "k3s-image-refresh.lock", "w", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RefreshError("another image refresh is running") from exc
        yield


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("check", "refresh"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[3], help="the git workspace")
    parser.add_argument("--only", action="append", help="an image name (repeatable)")
    parser.add_argument("--force", action="store_true", help="retry a failed candidate, and updates a rebuild could not apply")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--no-alerts", action="store_true")
    args = parser.parse_args(argv)
    # Under systemd stdout is a pipe: without this, results reach the journal only when the whole run ends.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    refresher = Refresher(args.state_dir)
    images = discover(args.root)
    if args.only:
        unknown = set(args.only) - {image.name for image in images}
        if unknown:
            print(f"error: no build script produces: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
    selected = [image for image in images if not args.only or image.name in args.only]
    apply = args.command == "refresh"
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"{stamp} {args.command}: {len(selected)} image(s) with a build script under {args.root}")
    try:
        with single_instance(args.state_dir):
            outcomes = refresher.refresh(selected, apply=apply, force=args.force)
            if not args.only:
                try:
                    for ref in refresher.unmanaged(images):
                        print(f"{ref}: unmanaged — the cluster runs it and no deploy/k3s/build-image.sh builds it")
                except RefreshError as exc:
                    outcomes.append(Outcome("cluster", "error", str(exc)))
                    print(f"cluster: error — {exc}")
            if apply and not args.no_alerts:
                send_alerts(refresher, outcomes, os.environ)
    except RefreshError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 1 if any(o.status in ("failed", "rolled-back", "error") for o in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main())
