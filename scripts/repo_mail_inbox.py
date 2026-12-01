"""Each repository's inbox agent: turn deliveries into reviewed items in that repository's backlog.

The same agent runs once per repository, the control plane included, with that repository's
purpose, README and open backlog as its context. It reads every new delivery of a batch together,
so overlapping material becomes one item, and it can add to an existing item instead of opening
another.

Nothing it writes reaches a tracked file by itself. Each result is a draft that waits for review,
listed in Clockwork's To Code with ``requires_human`` set. A person approves it (clear the flag,
or ``repo_mail.py review approve``), and only then is it written into the repository's
``BACKLOG.md``. Removing the To Code item, or ``review reject``, drops it.
"""

from __future__ import annotations

import datetime
import hashlib
import os
import re
import secrets
import shutil
import stat
import textwrap
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.error import HTTPError

import repo_mail_common as common
from repo_mail_common import BadAnswer, Deferred, MailError, Repo, Settings, ToCode

DRAFTS = "drafts.json"
PROCESSED = "processed"
NEW = "new"
PRIORITIES = ("P2", "P3", "P4")
RESERVED = {PROCESSED, DRAFTS}
ITEM_RE = re.compile(r"^- \[(?P<done>[ xX])\] ")
OPEN_LIMIT = 40
# Prompt labels mean nothing to a reader of the backlog.
LABEL_NOTE = re.compile(
    r"\s*\(?\b(?:sources?|deliver(?:y|ies))\b:?\s*M\d+(?:(?:\s*,|\s+and)?\s*M\d+)*\)?\.?",
    re.IGNORECASE,
)
BACKLOG_TEMPLATE = "# BACKLOG.md\n\n## Pending\n\n## In Progress\n\n## Done\n"


# ---------------------------------------------------------------------------
# Drafts and deliveries
# ---------------------------------------------------------------------------


def load_drafts(repo: Repo) -> dict[str, dict]:
    try:
        return common.read_json(repo.inbox / DRAFTS).get("drafts", {})
    except FileNotFoundError:
        return {}


def save_drafts(repo: Repo, drafts: dict[str, dict]) -> None:
    common.write_json(repo.inbox / DRAFTS, {"drafts": drafts})


def delivery_dirs(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(
        d
        for d in folder.iterdir()
        if not d.name.startswith(".") and not d.is_symlink() and (d / "delivery.json").is_file()
    )


def adopt(settings: Settings, repo: Repo, log: Callable[[str], None], now: float) -> None:
    """Give files dropped straight into an inbox the same envelope a routed delivery has."""
    for path in sorted(repo.inbox.iterdir()):
        if common.ignored_name(path.name) or path.name in RESERVED:
            continue
        mode = path.lstat().st_mode
        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)) or (path / "delivery.json").is_file():
            continue
        if not common.settled(path, settings, now):
            log(f"{repo.name}: {path.name} is still changing; waiting")
            continue
        identifier = (
            f"{common.now_stamp(now)[:10].replace('-', '')}-"
            f"{common.fingerprint(path, settings.max_files)}"
        )
        staging = repo.inbox / f".staging-{identifier}"
        common.private_dir(staging)
        common.private_dir(staging / "payload")
        common.write_json(
            staging / "delivery.json",
            {
                "id": identifier,
                "name": path.name,
                "source": "dropped",
                "destination": repo.name,
                "routed_at": common.now_stamp(now),
            },
        )
        os.rename(path, staging / "payload" / path.name)
        os.rename(staging, common.free_name(repo.inbox, identifier))


def finish_delivery(repo: Repo, folder: Path, now: float) -> None:
    envelope = common.read_json(folder / "delivery.json")
    envelope["processed_at"] = common.now_stamp(now)
    common.write_json(folder / "delivery.json", envelope)
    processed = common.private_dir(repo.inbox / PROCESSED)
    os.rename(folder, common.free_name(processed, folder.name))


# ---------------------------------------------------------------------------
# The repository's backlog
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Item:
    start: int  # line index of the item
    end: int  # line index after its last non-blank line
    section: str
    text: str
    key: str


def parse_backlog(text: str) -> list[Item]:
    """Open items (checkboxes outside a Done section that are not ticked)."""
    lines = text.split("\n")
    items: list[Item] = []
    section = ""
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("## "):
            section = line[3:].strip()
        match = ITEM_RE.match(line)
        if not match:
            index += 1
            continue
        end = index + 1
        while end < len(lines) and not re.match(r"^(- |\* |#{1,6} )", lines[end]):
            end += 1
        while end > index + 1 and not lines[end - 1].strip():
            end -= 1
        own: list[str] = []
        for part in lines[index:end]:
            if part.startswith("  - [inbox:"):
                break  # additions made by this agent do not change which item this is
            own.append(part)
        body = " ".join(" ".join(own).split())[6:]
        if match["done"] == " " and "done" not in section.casefold():
            key = hashlib.sha256(body.encode()).hexdigest()[:16]
            items.append(Item(index, end, section, body, key))
        index = end
    return items


def read_backlog(repo: Repo) -> str:
    try:
        with common.open_regular(repo.path / "BACKLOG.md") as stream:
            return stream.read().decode("utf-8")
    except FileNotFoundError:
        return BACKLOG_TEMPLATE


def item_state(text: str, identifier: str) -> str:
    """Whether the backlog entry written for a draft is "open", "done" or "missing".

    An entry is done when the item holding its marker is ticked or sits in a Done section."""
    marker = f"<!-- inbox:{identifier} -->"
    section, ticked, found = "", False, "missing"
    for line in text.split("\n"):
        if line.startswith("## "):
            section = line[3:].casefold()
        if match := ITEM_RE.match(line):
            ticked = match["done"] != " "
        elif re.match(r"^(- |\* |#{1,6} )", line):
            ticked = False
        if marker in line:
            if not (ticked or "done" in section):
                return "open"
            found = "done"
    return found


def holds_sources(draft: dict, backlog: str) -> bool:
    """Whether the files a draft came from must be kept: until its backlog item is checked off."""
    if draft["status"] in {"pending", "approved"}:
        return True
    if draft["status"] != "applied":
        return False
    state = item_state(backlog, draft["id"])
    # A finished item that was later pruned from the file stays finished.
    return state == "open" or (state == "missing" and not draft.get("seen_done"))


def _entry(draft: dict, indent: str, today: str) -> list[str]:
    body = f"[inbox:{today}] **{draft['title']}** ({draft['priority']}) — {draft['detail']}"
    wrapped = textwrap.wrap(
        body,
        width=118,
        initial_indent=f"{indent}- [ ] " if not indent else f"{indent}- ",
        subsequent_indent=f"{indent}  ",
        break_long_words=False,
        break_on_hyphens=False,
    )
    return [*wrapped, f"{indent}  <!-- inbox:{draft['id']} -->"]


def insert_item(text: str, draft: dict, today: str) -> str:
    """The backlog with the draft added; unchanged when it is already there."""
    if f"<!-- inbox:{draft['id']} -->" in text:
        return text
    lines = text.split("\n")
    target = draft.get("target_key")
    if target:
        for item in parse_backlog(text):
            if item.key == target:
                lines[item.end : item.end] = _entry(draft, "  ", today)
                return "\n".join(lines)
    block = _entry(draft, "", today)
    heading = next(
        (i for i, line in enumerate(lines) if re.fullmatch(r"## Pending\s*", line)), None
    )
    if heading is None:
        return "\n".join([text.rstrip("\n"), "", "## Pending", "", *block, ""])
    end = next(
        (i for i in range(heading + 1, len(lines)) if lines[i].startswith("## ")), len(lines)
    )
    last = end
    while last > heading + 1 and not lines[last - 1].strip():
        last -= 1
    after = lines[end:]
    return "\n".join([*lines[:last], "", *block, "", *after])


def write_backlog(repo: Repo, draft: dict, today: str) -> None:
    path = repo.path / "BACKLOG.md"
    for _ in range(3):
        try:
            before = path.lstat()
        except FileNotFoundError:
            before = None
        if before is not None and not stat.S_ISREG(before.st_mode):
            raise MailError(f"{repo.name}: BACKLOG.md is not a regular file")
        text = read_backlog(repo)
        updated = insert_item(text, draft, today)
        if updated == text and before is not None:
            return
        try:
            current = path.lstat()
        except FileNotFoundError:
            current = None
        stamp = [None if s is None else (s.st_ino, s.st_mtime_ns) for s in (before, current)]
        if stamp[0] == stamp[1]:
            mode = 0o644 if before is None else stat.S_IMODE(before.st_mode)
            common.write_atomic(path, updated, mode)
            return
    raise MailError(f"{repo.name}: BACKLOG.md kept changing while it was being updated")


# ---------------------------------------------------------------------------
# Drafting
# ---------------------------------------------------------------------------


def schema(targets: list[str], labels: list[str], max_items: int) -> dict:
    return {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "minItems": 1,
                "maxItems": max_items,
                "items": {
                    "type": "object",
                    "properties": {
                        "target": {"type": "string", "enum": targets},
                        "title": {"type": "string"},
                        "detail": {"type": "string"},
                        "priority": {"type": "string", "enum": list(PRIORITIES)},
                        "sources": {
                            "type": "array",
                            "minItems": 1,
                            "items": {"type": "string", "enum": labels},
                        },
                    },
                    "required": ["target", "title", "detail", "priority", "sources"],
                },
            }
        },
        "required": ["items"],
    }


def _readme_head(repo: Repo) -> str:
    try:
        with common.open_regular(repo.path / "README.md") as stream:
            text = stream.read(6000).decode("utf-8", "replace")
    except OSError:
        return ""
    text = re.sub(r"<!-- badges:start.*?badges:end -->", "", text, flags=re.DOTALL)
    return text[:1500]


def build_prompt(
    settings: Settings,
    repo: Repo,
    existing: list[Item],
    drafts: list[dict],
    batch: list[tuple[str, Path, dict]],
) -> str:
    parts = [f"REPOSITORY: {repo.name}\nPURPOSE: {repo.description or '(not stated)'}"]
    if repo.name == settings.control_plane:
        parts.append(
            "This repository is the portfolio control plane. A delivery marked with a proposed "
            "project, or one nobody could place, belongs to no repository yet. For each such "
            "project write exactly one item titled 'Decide a home for <project>': whether to "
            "create a repository or merge into one, and move the material there. Summarise what "
            "the material proposes. Do NOT write implementation work for it."
        )
    parts.append(f"README:\n{_readme_head(repo) or '(none)'}")
    listed = [f"E{n}: {i.text[:220]}" for n, i in enumerate(existing, 1)]
    parts.append("EXISTING items:\n" + ("\n".join(listed) or "(none)"))
    waiting = [f"D{n}: {d['title']} — {d['detail']}" for n, d in enumerate(drafts, 1)]
    parts.append("PENDING items:\n" + ("\n".join(waiting) or "(none)"))
    budget = settings.max_batch_chars // len(batch)
    for label, folder, envelope in batch:
        note = envelope.get("summary", "")
        project = envelope.get("proposed_project", "")
        header = f"DELIVERY {label}: {envelope.get('name', folder.name)}"
        if project:
            header += f"\nProposed project: {project}"
        if note:
            header += f"\nNote: {note}"
        content = "\n".join(
            common.describe(path, settings, budget)
            for path in sorted((folder / "payload").iterdir())
            if not path.is_symlink()
        )
        parts.append(f'{header}\n<delivery id="{label}">\n{content}\n</delivery>')
    return "\n\n".join(parts)


def apply_answer(
    settings: Settings,
    repo: Repo,
    answer: dict,
    existing: list[Item],
    waiting: list[dict],
    batch: list[tuple[str, Path, dict]],
    drafts: dict[str, dict],
    now: float,
) -> list[str]:
    """Validate a model answer into new or updated drafts. Returns the draft ids touched."""
    identifiers = {label: envelope["id"] for label, _, envelope in batch}
    targets: dict[str, object] = {f"E{n}": item for n, item in enumerate(existing, 1)}
    targets.update({f"D{n}": draft for n, draft in enumerate(waiting, 1)})
    raw = answer.get("items")
    names = {label: str(e.get("name", f.name)) for label, f, e in batch}

    def worded(value: object, limit: int) -> str:
        text = LABEL_NOTE.sub("", str(value or ""))
        for label, name in names.items():  # "M1 (notes.md)" is just "notes.md"
            text = text.replace(f"{label} ({name})", name)
            text = re.sub(rf"\s*\({label}\)", "", text)
        return common.clean(text, limit)

    valid = []
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict) or not common.clean(entry.get("title"), 120):
            continue
        cited = entry.get("sources")
        sources = sorted(
            {identifiers[s] for s in (cited if isinstance(cited, list) else []) if s in identifiers}
        )
        if not sources:
            continue
        priority = entry.get("priority")
        valid.append(
            {
                "target": targets.get(str(entry.get("target"))),
                "title": worded(entry.get("title"), 120),
                "detail": worded(entry.get("detail"), 900),
                "priority": priority if priority in PRIORITIES else "P3",
                "deliveries": sources,
            }
        )
    if not valid:
        raise BadAnswer("the model returned no usable items")
    valid = valid[: settings.max_items]
    for _, folder, envelope in batch:  # an item that names a delivery covers it
        name = envelope.get("name", folder.name)
        covered = any(envelope["id"] in entry["deliveries"] for entry in valid)
        if not covered:
            named = next((e for e in valid if name in f"{e['title']} {e['detail']}"), None)
            if named is not None:
                named["deliveries"] = sorted([*named["deliveries"], envelope["id"]])
    covered = {i for entry in valid for i in entry["deliveries"]}
    for _, folder, envelope in batch:
        if envelope["id"] not in covered:
            valid.append(manual_item(envelope.get("name", folder.name), envelope["id"]))
    touched = []
    for entry in valid:
        target = entry.pop("target")
        if isinstance(target, dict):  # a pending draft: replace its text, keep the history
            draft = drafts[target["id"]]
            draft.setdefault("history", []).append(
                {"title": draft["title"], "detail": draft["detail"]}
            )
            draft.update(
                title=entry["title"],
                detail=entry["detail"],
                priority=entry["priority"],
                deliveries=sorted({*draft["deliveries"], *entry["deliveries"]}),
                listed=False,
            )
        else:
            identifier = f"r-{secrets.token_hex(4)}"
            draft = drafts[identifier] = {
                **entry,
                "id": identifier,
                "status": "pending",
                "created": common.now_stamp(now),
                "listed": False,
            }
            if isinstance(target, Item):
                draft.update(target_key=target.key, target_title=target.text[:100])
        touched.append(draft["id"])
    return touched


def manual_item(name: str, identifier: str) -> dict:
    return {
        "target": None,
        "title": f"Review the delivery {common.clean(name, 70)} by hand",
        "detail": "The inbox agent produced no item for it; decide what work it calls for.",
        "priority": "P3",
        "deliveries": [identifier],
    }


def draft_inbox(
    settings: Settings,
    repo: Repo,
    *,
    model: common.Model,
    log: Callable[[str], None],
    now: float,
    dry_run: bool = False,
) -> bool:
    """Draft items for every new delivery in one repository's inbox."""
    if common.mailbox_problem(repo):
        return True
    ok = True
    if not dry_run:
        adopt(settings, repo, log, now)
    drafts = load_drafts(repo)
    drafted = {
        i
        for d in drafts.values()
        if d["status"] in {"pending", "approved", "applied"}
        for i in d["deliveries"]
    }
    queue = []
    for folder in delivery_dirs(repo.inbox):
        envelope = common.read_json(folder / "delivery.json")
        if envelope.get("id") in drafted:  # drafted by a run that stopped before filing it
            if not dry_run:
                finish_delivery(repo, folder, now)
            continue
        queue.append((folder, envelope))
    queue.sort(key=lambda pair: (pair[1].get("routed_at", ""), pair[0].name))
    system = (common.PROMPT_DIR / "repo-mail-inbox.md").read_text("utf-8")
    for offset in range(0, len(queue), settings.max_deliveries):
        batch = [
            (f"M{n}", folder, envelope)
            for n, (folder, envelope) in enumerate(
                queue[offset : offset + settings.max_deliveries], 1
            )
        ]
        existing = parse_backlog(read_backlog(repo))[:OPEN_LIMIT]
        waiting = [d for d in drafts.values() if d["status"] == "pending"][:OPEN_LIMIT]
        targets = [
            NEW,
            *(f"E{n}" for n in range(1, len(existing) + 1)),
            *(f"D{n}" for n in range(1, len(waiting) + 1)),
        ]
        try:
            answer = model(
                replace(settings, model=settings.inbox_model),
                system,
                build_prompt(settings, repo, existing, waiting, batch),
                schema(targets, [label for label, _, _ in batch], settings.max_items),
            )
            touched = apply_answer(settings, repo, answer, existing, waiting, batch, drafts, now)
        except Deferred:
            raise
        except BadAnswer as exc:
            attempts = 1 + max(envelope.get("attempts", 0) for _, _, envelope in batch)
            log(f"error: {repo.name}: {exc} (attempt {attempts})")
            if attempts < settings.max_attempts:
                ok = False
                if not dry_run:
                    for _, folder, envelope in batch:
                        envelope["attempts"] = attempts
                        common.write_json(folder / "delivery.json", envelope)
                continue
            fallback = {
                "items": [
                    {**manual_item(e.get("name", f.name), e["id"]), "sources": [label]}
                    for label, f, e in batch
                ]
            }
            touched = apply_answer(settings, repo, fallback, [], [], batch, drafts, now)
        except (OSError, MailError) as exc:
            log(f"error: {repo.name}: {exc}")
            ok = False
            continue
        if dry_run:
            for identifier in touched:
                draft = drafts[identifier]
                log(f"{repo.name}: would draft {draft['priority']} {draft['title']}")
                log(f"    {draft['detail']}")
            continue
        save_drafts(repo, drafts)
        for _, folder, _ in batch:
            finish_delivery(repo, folder, now)
        log(f"{repo.name}: {len(batch)} delivery(ies) -> {len(touched)} item(s) for review")
    return ok


# ---------------------------------------------------------------------------
# Review
# ---------------------------------------------------------------------------


def review_title(draft: dict) -> str:
    title = f"[review:{draft['id']}] {draft['title']} — {draft['detail']}"
    if draft.get("target_title"):
        title += f" (adds to: {draft['target_title']})"
    return title


def _listed_item(items: list[tuple[str, dict]], draft: dict) -> tuple[str, dict] | None:
    tag = f"[review:{draft['id']}]"
    return next(((g, i) for g, i in items if tag in str(i.get("title", ""))), None)


def _edited(draft: dict, item: dict) -> None:
    """Take over wording and priority a reviewer changed on the To Code item."""
    text = str(item.get("title", ""))
    if text == draft.get("todo_title"):
        draft["priority"] = item.get("priority") or draft["priority"]
        return
    text = text.replace(f"[review:{draft['id']}]", "")
    text = re.sub(r"\s*\(adds to: .*\)\s*$", "", text)
    title, _, detail = text.partition(" — ")
    draft["title"] = common.clean(title, 120) or draft["title"]
    draft["detail"] = common.clean(detail, 1400) or draft["detail"]
    draft["priority"] = item.get("priority") or draft["priority"]


def approve(settings: Settings, repo: Repo, draft: dict, log: Callable[[str], None]) -> bool:
    problem = common.privacy_problem(settings, repo, f"{draft['title']} {draft['detail']}")
    if problem:
        draft["note"] = f"approval blocked: {problem}"
        log(f"{repo.name}: {draft['id']} approval blocked: {problem}")
        return False
    draft["status"] = "approved"
    draft.pop("note", None)
    return True


def sync_repo(
    settings: Settings,
    repo: Repo,
    todo: ToCode | None,
    items: list[tuple[str, dict]] | None,
    log: Callable[[str], None],
    now: float,
) -> bool:
    """Bring one repository's drafts, its To Code entries and its backlog into agreement.

    ``items`` is the current To Code list, or None when it could not be read."""
    if common.mailbox_problem(repo):
        return True
    drafts = load_drafts(repo)
    if not drafts:
        return True
    today = datetime.date.fromtimestamp(now).isoformat()
    ok = True
    for draft in drafts.values():
        try:
            entry = _listed_item(items, draft) if items is not None else None
            if draft["status"] == "pending" and draft["listed"] and items is not None:
                if entry is None or entry[1].get("done") in (True, "True", "true"):
                    draft["status"] = "dismissed"
                    log(f"{repo.name}: {draft['id']} dismissed from To Code")
                elif not entry[1].get("requires_human"):
                    _edited(draft, entry[1])
                    if not approve(settings, repo, draft, log):
                        todo.hold(*entry)
            if draft["status"] == "pending" and not draft["listed"] and items is not None:
                title = review_title(draft)
                todo.add(repo.group, repo.name, title, draft["priority"], requires_human=True)
                if entry is not None and entry[1]["title"] != title:
                    todo.delete(*entry)
                draft.update(listed=True, todo_title=title)
            if draft["status"] == "approved":
                if not draft.get("written"):
                    write_backlog(repo, draft, today)
                    draft["written"] = True
                    save_drafts(repo, drafts)
                    log(f"{repo.name}: {draft['id']} written to BACKLOG.md")
                if todo is None:
                    draft["status"] = "applied"
                elif items is not None:
                    todo.add(
                        repo.group,
                        repo.name,
                        f"[inbox:{draft['id']}] {draft['title']} — {draft['detail']}",
                        draft["priority"],
                        requires_human=False,
                    )
                    if entry is not None:
                        todo.delete(*entry)
                    draft["status"] = "applied"
            if draft["status"] == "applied":
                state = item_state(read_backlog(repo), draft["id"])
                if state == "done":
                    draft["seen_done"] = True
                elif state == "open":
                    draft.pop("seen_done", None)
            if draft["status"] in {"rejected", "dismissed"} and draft["listed"]:
                if entry is not None:
                    todo.delete(*entry)
                if items is not None:
                    draft["listed"] = False
        except (OSError, MailError, HTTPError, ValueError, KeyError) as exc:
            log(f"error: {repo.name}: {draft['id']}: {exc}")
            ok = False
        save_drafts(repo, drafts)
    return ok


def find_draft(repos: dict[str, Repo], identifier: str) -> tuple[Repo, dict, dict]:
    for repo in repos.values():
        if common.mailbox_problem(repo):
            continue
        drafts = load_drafts(repo)
        if identifier in drafts:
            return repo, drafts, drafts[identifier]
    raise MailError(f"no draft {identifier}")


def merge(repos: dict[str, Repo], keep: str, others: list[str]) -> None:
    """Fold other pending drafts of the same repository into one."""
    repo, drafts, target = find_draft(repos, keep)
    for identifier in others:
        other = drafts.get(identifier)
        if identifier == keep or other is None or other["status"] != "pending":
            raise MailError(f"{identifier} is not another pending draft of {repo.name}")
        target.setdefault("history", []).append(
            {"title": target["title"], "detail": target["detail"]}
        )
        target["detail"] = common.clean(
            f"{target['detail']} Also: {other['title']} — {other['detail']}", 1400
        )
        target["priority"] = min(target["priority"], other["priority"])
        target["deliveries"] = sorted({*target["deliveries"], *other["deliveries"]})
        target["listed"] = False
        other["status"] = "rejected"
        other["note"] = f"merged into {keep}"
    if target["status"] != "pending":
        raise MailError(f"{keep} is not pending")
    save_drafts(repo, drafts)


def reroute(repos: dict[str, Repo], delivery: str, destination: Repo) -> str:
    """Move a delivery to another inbox and withdraw the drafts that came only from it."""
    for repo in repos.values():
        if common.mailbox_problem(repo):
            continue
        for folder in (repo.inbox / delivery, repo.inbox / PROCESSED / delivery):
            if not (folder / "delivery.json").is_file():
                continue
            if repo.name == destination.name:
                raise MailError("the delivery is already in that inbox")
            common.ensure_mailboxes(destination)
            target = destination.inbox / delivery
            if os.path.lexists(target):
                raise MailError("the destination already has this delivery")
            drafts = load_drafts(repo)
            for draft in drafts.values():
                if delivery not in draft["deliveries"]:
                    continue
                draft["deliveries"].remove(delivery)
                if not draft["deliveries"] and draft["status"] == "pending":
                    draft.update(status="rejected", note=f"rerouted to {destination.name}")
            envelope = common.read_json(folder / "delivery.json")
            for key in ("processed_at", "attempts", "proposed_project"):
                envelope.pop(key, None)
            envelope.update(destination=destination.name, reason="rerouted by a reviewer")
            shutil.move(folder, target)
            common.write_json(target / "delivery.json", envelope)
            save_drafts(repo, drafts)
            return repo.name
    raise MailError(f"no delivery {delivery}")
