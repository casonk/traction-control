#!/usr/bin/env python3
"""Portfolio repo mail: inboxes, outboxes, the routing agent, inbox agents, review and expiry.

``run`` is what the timer calls: apply reviewed items, route new deliveries, have each
repository's inbox agent draft items, list them for review, then expire old deliveries.
See ``docs/repo-mail.md``.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import os
import shutil
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import repo_mail_archive as vaults  # noqa: E402
import repo_mail_common as common  # noqa: E402
import repo_mail_expiry as expiry  # noqa: E402
import repo_mail_inbox as inbox  # noqa: E402
import repo_mail_router as router  # noqa: E402
from repo_mail_common import Deferred, MailError, Repo, Settings, ToCode  # noqa: E402

STUCK_DAYS = 2


def log(message: str) -> None:
    print(message, flush=True)


@contextlib.contextmanager
def locked(settings: Settings, *, wait: bool) -> Iterator[bool]:
    """Hold the one mail lock; yields False instead of waiting when ``wait`` is False."""
    settings.state_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with settings.state_file.with_suffix(".lock").open("w") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if not wait:
                yield False
                return
            log("waiting for a mail run that is in progress...")
            fcntl.flock(stream, fcntl.LOCK_EX)
        yield True


def load_state(settings: Settings) -> dict:
    try:
        return common.read_json(settings.state_file)
    except FileNotFoundError:
        return {}


def todo_client(settings: Settings) -> ToCode | None:
    return ToCode(settings.clockwork_url) if settings.clockwork_url else None


def init(repos: dict[str, Repo], *, check: bool = False) -> bool:
    ok = True
    created = 0
    for repo in repos.values():
        try:
            if check:
                if problem := common.mailbox_problem(repo):
                    log(f"attention: {repo.name}: {problem}")
                    ok = False
            elif common.ensure_mailboxes(repo):
                created += 1
        except (OSError, MailError) as exc:
            log(f"error: {repo.name}: {exc}")
            ok = False
    if created:
        log(f"created mailboxes in {created} repository(ies)")
    return ok


def sync(settings: Settings, repos: dict[str, Repo], todo: ToCode | None, now: float) -> bool:
    items = None
    ok = True
    if todo is not None:
        try:
            items = todo.items()
        except (OSError, ValueError, KeyError) as exc:
            log(f"To Code is unavailable; its updates wait ({exc})")
            ok = False
    for repo in repos.values():
        ok &= inbox.sync_repo(settings, repo, todo, items, log, now)
    return ok


def process(
    settings: Settings,
    repos: list[Repo],
    *,
    model: common.Model,
    now: float,
    dry_run: bool = False,
) -> bool:
    ok = True
    for repo in repos:
        try:
            ok &= inbox.draft_inbox(settings, repo, model=model, log=log, now=now, dry_run=dry_run)
        except Deferred as exc:
            log(f"deferred: {exc}")
            break
        except (OSError, MailError, ValueError) as exc:
            log(f"error: {repo.name}: {exc}")
            ok = False
    return ok


def run(
    settings: Settings,
    *,
    model: common.Model = common.ask_model,
    todo: ToCode | None = None,
    clock: Callable[[], float] = time.time,
) -> int:
    repos = common.discover_repos(settings)
    settings.state_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    state = load_state(settings)

    def save() -> None:
        common.write_json(settings.state_file, state)

    todo = todo or todo_client(settings)
    ok = init(repos)
    ok &= sync(settings, repos, todo, clock())
    ok &= router.route(settings, repos, state, save, model=model, log=log, now=clock())
    ok &= process(settings, list(repos.values()), model=model, now=clock())
    ok &= sync(settings, repos, todo, clock())
    ok &= expiry.expire(settings, repos, state, save, log=log, now=clock())
    return 0 if ok else 1


def status(settings: Settings, repos: dict[str, Repo], now: float) -> list[str]:
    """Print what is waiting; return the lines that need attention."""
    attention: list[str] = []
    waiting = 0
    for repo in repos.values():
        if problem := common.mailbox_problem(repo):
            attention.append(f"{repo.name}: {problem}")
            continue
        pending = [d for d in inbox.load_drafts(repo).values() if d["status"] == "pending"]
        queued = inbox.delivery_dirs(repo.inbox)
        if pending or queued:
            log(
                f"{repo.name}: {len(pending)} item(s) to review, {len(queued)} delivery(ies) queued"
            )
        waiting += len(pending)
        old = [
            d for d in pending if common.age_days(d["created"], now) > settings.review_max_age_days
        ]
        if old:
            attention.append(
                f"{repo.name}: {len(old)} item(s) unreviewed for more than "
                f"{settings.review_max_age_days} days"
            )
        attention += [f"{repo.name}: {d['id']} {d['note']}" for d in pending if d.get("note")]
        backlog = inbox.read_backlog(repo)
        attention += [
            f"{repo.name}: {d['id']} is no longer in BACKLOG.md, so its source files stay held "
            "(review release)"
            for d in inbox.load_drafts(repo).values()
            if inbox.holds_sources(d, backlog)
            and d["status"] == "applied"
            and inbox.item_state(backlog, d["id"]) == "missing"
        ]
        for folder in queued:
            routed = common.read_json(folder / "delivery.json").get("routed_at")
            if routed and common.age_days(routed, now) > STUCK_DAYS:
                attention.append(f"{repo.name}: delivery {folder.name} has not been processed")
    state = load_state(settings)
    for path in state.get("unremovable", {}):
        if os.path.lexists(path):
            attention.append(f"expired and archived, but cannot be removed: {path}")
    for path in expiry.untracked(settings, state):
        attention.append(f"not routed by repo mail, so never expired: {path}")
    try:
        attention += vaults.problems(vaults.open_vault(settings), state)
    except (OSError, MailError) as exc:
        attention.append(f"archiving is unavailable, so nothing expires: {exc}")
    log(f"{waiting} item(s) waiting for review")
    for line in attention:
        log(f"attention: {line}")
    return attention


def show(draft: dict, repo: Repo) -> None:
    log(f"{draft['id']}  {repo.name} ({repo.visibility})  {draft['status']}  {draft['priority']}")
    log(f"  {draft['title']}")
    log(f"  {draft['detail']}")
    if draft.get("target_title"):
        log(f"  adds to: {draft['target_title']}")
    if draft.get("note"):
        log(f"  note: {draft['note']}")
    for delivery in draft["deliveries"]:
        for folder in (repo.inbox / delivery, repo.inbox / inbox.PROCESSED / delivery):
            if folder.is_dir():
                log(f"  delivery {delivery}: {folder / 'payload'}")


def review(settings: Settings, repos: dict[str, Repo], args: argparse.Namespace) -> int:
    if args.action in {"list", "show"}:
        if args.action == "show":
            for identifier in args.ids:
                repo, _, draft = inbox.find_draft(repos, identifier)
                show(draft, repo)
            return 0
        wanted = common.find_repo(repos, args.repo).name if args.repo else ""
        count = 0
        for repo in repos.values():
            if (wanted and repo.name != wanted) or common.mailbox_problem(repo):
                continue
            for draft in inbox.load_drafts(repo).values():
                if draft["status"] in {"pending", "approved"}:
                    show(draft, repo)
                    count += 1
        log(f"{count} item(s) open")
        return 0
    ok = True
    touched: dict[str, Repo] = {}
    if args.action == "merge":
        if len(args.ids) < 2:
            raise MailError("merge needs the draft to keep and at least one other")
        inbox.merge(repos, args.ids[0], args.ids[1:])
        repo, _, _ = inbox.find_draft(repos, args.ids[0])
        touched[repo.name] = repo
    elif args.action == "reroute":
        if len(args.ids) != 1 or not args.to:
            raise MailError("reroute needs one delivery id and --to REPOSITORY")
        destination = common.find_repo(repos, args.to)
        source = inbox.reroute(repos, args.ids[0], destination)
        state = load_state(settings)
        for record in state.get("routed", {}).values():
            if record["id"] == args.ids[0]:
                record["destination"] = destination.name
        common.write_json(settings.state_file, state)
        touched[source] = repos[source]
        log(f"moved to the {destination.name} inbox; the next run drafts it there")
    else:
        for identifier in args.ids:
            repo, drafts, draft = inbox.find_draft(repos, identifier)
            wanted = "applied" if args.action == "release" else "pending"
            if draft["status"] != wanted:
                log(f"{identifier} is already {draft['status']}")
                ok = False
                continue
            if args.action == "release":
                draft["status"] = "released"
                log(f"{identifier} released; its source files may now expire")
            elif args.action == "approve":
                ok &= inbox.approve(settings, repo, draft, log)
            else:
                draft["status"] = "rejected"
                log(f"{identifier} rejected")
            inbox.save_drafts(repo, drafts)
            touched[repo.name] = repo
    ok &= sync(settings, touched, todo_client(settings), time.time())
    return 0 if ok else 1


def archives(settings: Settings, args: argparse.Namespace) -> int:
    vault = vaults.open_vault(settings)
    state = load_state(settings)
    if args.action == "restore":
        if len(args.names) != 1 or not args.to:
            raise MailError("restore needs one archive name and --to FOLDER")
        used = vaults.restore(vault, state, args.names[0], Path(args.to).expanduser())
        log(f"restored {used} into {args.to}")
        return 0
    known = vaults.names(vault, state)
    if unknown := sorted(set(args.names) - set(known)):
        raise MailError(f"no such archive: {', '.join(unknown)}")
    bad = 0
    for name in args.names or known:
        record = state.get("archives", {}).get(name, {})
        if args.action == "list":
            log(f"{name}  {record.get('owner', '?')}/{record.get('name', '?')}")
            continue
        for label, root in (("archive", vault.primary), ("backup", vault.backup)):
            if problem := vaults.check(vault, state, name, root / name):
                log(f"{name}: {label} copy: {problem}")
                bad += 1
    if args.action == "list":
        log(f"{len(known)} archive(s)")
    else:
        log(f"{len(args.names or known)} archive(s) checked, {bad} bad copy(ies)")
    return 1 if bad else 0


def send(settings: Settings, repos: dict[str, Repo], args: argparse.Namespace) -> int:
    path = Path(args.path).expanduser()
    if path.is_symlink() or not path.exists():
        raise MailError(f"no such file or folder: {path}")
    sender = common.find_repo(repos, args.sender or str(Path.cwd()))
    recipient = common.find_repo(repos, args.to).name if args.to else ""
    name = path.resolve().name
    if router.never_routed(common.Source(f"outbox:{sender.name}", sender.outbox), name):
        raise MailError(f"the router never picks up the name {name}; rename it and send again")
    common.ensure_mailboxes(sender)
    target = common.free_name(sender.outbox, name)
    staging = sender.outbox / f".staging-{target.name}"
    try:
        common.copy_delivery(path.resolve(), staging, settings.max_files)
        if recipient:
            common.write_json(
                target.with_name(target.name + router.SIDECAR),
                {"to": recipient, "note": args.note or ""},
            )
        os.rename(staging, target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    log(f"queued in the {sender.name} outbox for {recipient or 'the router to decide'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=common.DEFAULT_CONFIG)
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("init", help="create every repository's mailboxes")
    setup.add_argument("--check", action="store_true", help="report only")
    mail = commands.add_parser("send", help="queue a file or folder in an outbox")
    mail.add_argument("path")
    mail.add_argument("--to", help="destination repository; omit to let the router decide")
    mail.add_argument("--from", dest="sender", help="sending repository (default: this one)")
    mail.add_argument("--note", help="one line for the receiving inbox agent")
    for name, text in (
        ("run", "everything the timer does"),
        ("route", "move deliveries to inboxes"),
        ("process", "have inbox agents draft items"),
        ("expire", "archive and remove old deliveries"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("--settle", type=int, help="seconds a delivery must be unchanged")
        if name != "run":
            command.add_argument("--dry-run", action="store_true")
        if name == "process":
            command.add_argument("--repo", help="one repository's inbox agent")
    check = commands.add_parser("status", help="what is waiting")
    check.add_argument("--check", action="store_true", help="exit 1 if something needs attention")
    reviewer = commands.add_parser("review", help="review drafted items")
    reviewer.add_argument(
        "action", choices=["list", "show", "approve", "reject", "merge", "reroute", "release"]
    )
    reviewer.add_argument("ids", nargs="*")
    reviewer.add_argument("--repo")
    reviewer.add_argument("--to")
    stored = commands.add_parser("archive", help="list, verify or restore expired mail")
    stored.add_argument("action", choices=["list", "verify", "restore"])
    stored.add_argument("names", nargs="*", help="archive names as listed")
    stored.add_argument("--to", help="restore: a new or empty folder")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = common.load_settings(args.config)
        if getattr(args, "settle", None) is not None:
            settings = replace(settings, settle_seconds=args.settle)
        if args.command == "status":
            attention = status(settings, common.discover_repos(settings), time.time())
            return 1 if args.check and attention else 0
        if args.command == "archive":
            return archives(settings, args)
        if args.command == "init" and args.check:
            return 0 if init(common.discover_repos(settings), check=True) else 1
        if args.command == "review" and args.action in {"list", "show"}:
            return review(settings, common.discover_repos(settings), args)
        with locked(settings, wait=args.command != "run") as held:
            if not held:
                log("another run is in progress")
                return 0
            if args.command == "run":
                return run(settings)
            repos = common.discover_repos(settings)
            if args.command == "init":
                return 0 if init(repos) else 1
            if args.command == "send":
                return send(settings, repos, args)
            if args.command == "review":
                return review(settings, repos, args)
            state = load_state(settings)

            def save() -> None:
                common.write_json(settings.state_file, state)

            if args.command == "route":
                ok = router.route(
                    settings,
                    repos,
                    state,
                    save,
                    model=common.ask_model,
                    log=log,
                    now=time.time(),
                    dry_run=args.dry_run,
                )
            elif args.command == "process":
                chosen = [common.find_repo(repos, args.repo)] if args.repo else repos.values()
                ok = process(
                    settings,
                    list(chosen),
                    model=common.ask_model,
                    now=time.time(),
                    dry_run=args.dry_run,
                )
                if not args.dry_run:
                    ok &= sync(settings, repos, todo_client(settings), time.time())
            else:
                ok = expiry.expire(
                    settings, repos, state, save, log=log, now=time.time(), dry_run=args.dry_run
                )
            return 0 if ok else 1
    except (OSError, ValueError, MailError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
