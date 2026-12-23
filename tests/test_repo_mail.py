"""Repo mail: deliveries are routed, drafted, reviewed and expired without loss or leakage."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import zipfile
from dataclasses import replace
from email.message import Message
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import repo_mail as cli  # noqa: E402
import repo_mail_archive as vaults  # noqa: E402
import repo_mail_common as common  # noqa: E402
import repo_mail_expiry as expiry  # noqa: E402
import repo_mail_inbox as inbox  # noqa: E402
import repo_mail_router as router  # noqa: E402

# Git hooks export these; a test repository must not resolve to the real one.
GIT_FREE = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
DAY = 86400


def git(path: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, env=GIT_FREE)


def route_answer(repo="widget", new_project=""):
    return {"summary": "A delivery", "repo": repo, "new_project": new_project, "reason": "fits"}


def items(*entries):
    return {"items": list(entries)}


def item(title="Build the thing", target="new", sources=("M1",), priority="P3"):
    return {
        "target": target,
        "title": title,
        "detail": f"Details for {title}.",
        "priority": priority,
        "sources": list(sources),
    }


class FakeModel:
    """Answers routing and inbox requests from separate queues; the last answer repeats."""

    def __init__(self, routes=None, drafts=None):
        self.routes = list(routes or [route_answer()])
        self.drafts = list(drafts or [items(item())])
        self.prompts = []

    def __call__(self, settings, system, prompt, schema):
        self.prompts.append(prompt)
        queue = self.drafts if "items" in schema["properties"] else self.routes
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeToCode:
    def __init__(self):
        self.entries = []
        self.down = False

    def items(self):
        if self.down:
            raise URLError("down")
        return [(g, dict(i)) for g, i in self.entries]

    def add(self, group, repo, title, priority, *, requires_human):
        if any(i["title"] == title for _, i in self.entries):
            return
        entry = {"title": title, "repo": repo, "priority": priority, "done": False}
        if requires_human:
            entry["requires_human"] = "yes"
        self.entries.append((group, entry))

    def hold(self, group, item):
        self._find(item)["requires_human"] = "yes"

    def delete(self, group, item):
        self.entries = [(g, i) for g, i in self.entries if i["title"] != item["title"]]

    def _find(self, wanted):
        return next(i for _, i in self.entries if i["title"] == wanted["title"])


class MailCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name)
        self.root = self.tmp / "git"
        self.dev = self.tmp / "dev"
        self.dev.mkdir()
        for relative, slug in (
            ("util-repos/traction-control", "owner/traction-control"),
            ("util-repos/widget", "owner/widget"),
            ("ledger", "owner/hidden-ledger"),
        ):
            path = self.root / relative
            path.mkdir(parents=True)
            git(path, "init", "-q")
            git(path, "config", "remote.origin.url", f"git@github.com:{slug}.git")
            (path / "BACKLOG.md").write_text(
                "# BACKLOG.md\n\n## Pending\n\n- [ ] Existing work on\n  two lines.\n\n"
                "## In Progress\n\n## Done\n\n- [x] Old.\n"
            )
        widget = self.root / "util-repos/widget"
        (widget / ".github").mkdir()
        (widget / ".github/repository.toml").write_text(
            '[repository]\ndescription = "Builds widgets"\n'
        )
        (widget / "README.md").write_text("# widget\nThe widget service.\n")
        self.visibility = self.tmp / "visibility"
        self.visibility.mkdir(mode=0o700)
        self._registry("private", [{"id": "R_1", "slug": "owner/hidden-ledger"}])
        self._registry(
            "public",
            [
                {"id": "R_2", "slug": "owner/traction-control"},
                {"id": "R_3", "slug": "owner/widget"},
            ],
        )
        self.settings = common.Settings(
            portfolio_root=self.root,
            state_file=self.tmp / "state/state.json",
            archive_dir=self.tmp / "archive",
            visibility_dir=self.visibility,
            settle_seconds=0,
            sources=(common.Source("dev-share", self.dev, ("BACKLOG.md",)),),
        )
        self.todo = FakeToCode()

    def _registry(self, kind, repositories):
        path = self.visibility / f"{kind}.local.json"
        path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "registry_id": "test",
                    "generation": 1,
                    "visibility": kind,
                    "repositories": repositories,
                }
            )
        )
        path.chmod(0o600)

    @property
    def repos(self):
        return common.discover_repos(self.settings)

    def repo(self, name="widget"):
        return self.repos[name]

    def run_mail(self, model=None, now=None):
        model = model or FakeModel()
        output = io.StringIO()
        clock = (lambda: now) if now else time.time
        with contextlib.redirect_stdout(output):
            code = cli.run(self.settings, model=model, todo=self.todo, clock=clock)
        return code, output.getvalue()

    def drafts(self, name="widget"):
        return list(inbox.load_drafts(self.repo(name)).values())

    def backlog(self, name="widget"):
        return (self.repo(name).path / "BACKLOG.md").read_text()

    def clear_flag(self):
        for _, entry in self.todo.entries:
            entry.pop("requires_human", None)


class MailboxTests(MailCase):
    def test_discovery_reads_group_description_and_visibility(self):
        repos = self.repos
        self.assertEqual(set(repos), {"traction-control", "widget", "ledger"})
        self.assertEqual(
            (repos["widget"].group, repos["widget"].description, repos["widget"].visibility),
            ("util", "Builds widgets", "public"),
        )
        self.assertEqual(
            (repos["ledger"].group, repos["ledger"].visibility), ("dedicated", "private")
        )

    def test_worktrees_archives_and_vendored_checkouts_are_not_repositories(self):
        for relative in ("archive-repos/old/.git", "util-repos/widget/vendor/fork/.git"):
            (self.root / relative).mkdir(parents=True)
        (self.root / "util-repos/tree").mkdir()
        (self.root / "util-repos/tree/.git").write_text("gitdir: elsewhere\n")
        self.assertEqual(len(self.repos), 3)

    def test_mailboxes_ignore_themselves_without_touching_tracked_files(self):
        repo = self.repo()
        self.assertTrue(common.ensure_mailboxes(repo))
        self.assertFalse(common.ensure_mailboxes(repo))
        (repo.inbox / "private.txt").write_text("x")
        status = subprocess.run(
            ["git", "-C", str(repo.path), "status", "--porcelain", "--untracked-files=all"],
            capture_output=True,
            text=True,
            env=GIT_FREE,
        ).stdout
        self.assertNotIn(".inbox", status)
        self.assertNotIn(".outbox", status)

    def test_a_planted_symlink_is_refused(self):
        repo = self.repo()
        (repo.path / ".inbox").symlink_to(self.tmp)
        with self.assertRaises(common.MailError):
            common.ensure_mailboxes(repo)

    def test_tracked_mailbox_names_are_refused(self):
        repo = self.repo()
        (repo.path / ".inbox").mkdir()
        (repo.path / ".inbox/kept").write_text("x")
        git(repo.path, "add", ".inbox/kept")
        with self.assertRaises(common.MailError):
            common.ensure_mailboxes(repo)


class RoutingTests(MailCase):
    def test_drop_folder_delivery_reaches_the_repository_and_is_filed(self):
        (self.dev / "notes.md").write_text("Build a widget")
        model = FakeModel()

        code, log = self.run_mail(model)

        self.assertEqual(code, 0, log)
        self.assertEqual((self.dev / "sorted/widget/notes.md").read_text(), "Build a widget")
        processed = list((self.repo().inbox / "processed").iterdir())
        self.assertEqual((processed[0] / "payload/notes.md").read_text(), "Build a widget")
        self.assertIn("The widget service.", model.prompts[-1])
        self.assertIn("Existing work on two lines.", model.prompts[-1])

    def test_new_projects_and_unsure_answers_go_to_the_control_plane(self):
        for answer, project in (
            (route_answer("new-project", "Fresh Idea"), "fresh-idea"),
            (route_answer("unsure"), "unsorted"),
            (route_answer("../../etc"), "unsorted"),
            (route_answer("new-project", "duplicates"), "unsorted"),
        ):
            decision = router.decide(answer, self.repos, "traction-control")
            self.assertEqual(
                (decision["destination"], decision["project"]), ("traction-control", project)
            )
        self.assertEqual(
            router.decide(route_answer("new-project", "widget"), self.repos, "x")["destination"],
            "widget",
        )

    def test_an_addressed_outbox_item_needs_no_model(self):
        common.ensure_mailboxes(self.repo())
        source = self.tmp / "report.md"
        source.write_text("for the ledger")
        arguments = cli.build_parser().parse_args(
            ["send", str(source), "--from", "widget", "--to", "ledger", "--note", "please"]
        )
        with contextlib.redirect_stdout(io.StringIO()):
            cli.send(self.settings, self.repos, arguments)
        model = FakeModel(routes=[AssertionError("the router asked the model")])

        code, log = self.run_mail(model)

        self.assertEqual(code, 0, log)
        self.assertEqual(self.drafts("ledger")[0]["status"], "pending")
        sent = list((self.repo().outbox / "sent").iterdir())[0]
        self.assertTrue((sent / "report.md").is_file())
        self.assertTrue((sent / "report.md.route.json").is_file())
        self.assertFalse((self.repo().outbox / "report.md").exists())

    def test_an_unknown_address_is_reported_and_nothing_moves(self):
        common.ensure_mailboxes(self.repo())
        (self.repo().outbox / "a.md").write_text("x")
        (self.repo().outbox / "a.md.route.json").write_text('{"to": "nowhere"}')
        code, log = self.run_mail()
        self.assertEqual(code, 1)
        self.assertIn("unknown repository", log)
        self.assertTrue((self.repo().outbox / "a.md").exists())

    def send(self, *arguments):
        parsed = cli.build_parser().parse_args(["send", *arguments])
        with contextlib.redirect_stdout(io.StringIO()):
            return cli.send(self.settings, self.repos, parsed)

    def test_the_same_file_sent_to_a_second_repository_is_delivered(self):
        source = self.tmp / "report.md"
        source.write_text("for two")
        model = FakeModel(routes=[AssertionError("the router asked the model")])
        for recipient in ("ledger", "traction-control"):
            self.send(str(source), "--from", "widget", "--to", recipient, "--note", recipient)
            code, log = self.run_mail(model)
            self.assertEqual(code, 0, log)

        delivered = {
            name: list((self.repo(name).inbox / "processed").glob("*/payload/report.md"))
            for name in ("ledger", "traction-control")
        }
        self.assertEqual([len(found) for found in delivered.values()], [1, 1], delivered)
        ids = {found[0].parents[1].name for found in delivered.values()}
        self.assertEqual(len(ids), 2)
        sidecars = (self.repo().outbox / "sent").glob("*/report.md.route.json")
        self.assertEqual(
            sorted(json.loads(p.read_text())["to"] for p in sidecars),
            ["ledger", "traction-control"],
        )

        self.send(str(source), "--from", "widget", "--to", "ledger")
        code, log = self.run_mail(model)
        self.assertIn("same content as an earlier delivery", log)

    def test_a_record_from_before_destinations_were_keyed_still_counts(self):
        source = self.tmp / "report.md"
        source.write_text("once")
        self.send(str(source), "--from", "widget", "--to", "ledger")
        self.run_mail()
        state = json.loads(self.settings.state_file.read_text())
        state["routed"] = {k.split(">")[0]: v for k, v in state["routed"].items()}
        self.settings.state_file.write_text(json.dumps(state))

        self.send(str(source), "--from", "widget", "--to", "ledger")
        code, log = self.run_mail()
        self.assertIn("same content as an earlier delivery", log)

    def test_send_refuses_names_the_router_never_picks_up(self):
        names = (".editorconfig", "dump.tmp", "~$draft.docx", "sent", "sorted", "a.route.json")
        for name in names:
            source = self.tmp / name
            source.write_text("x")
            with self.subTest(name=name), self.assertRaisesRegex(common.MailError, "never"):
                self.send(str(source), "--from", "widget", "--to", "ledger")
        outbox = self.repo().outbox
        self.assertEqual([p.name for p in outbox.glob("*") if p.name != ".gitignore"], [])

    def test_identical_content_is_not_delivered_twice(self):
        (self.dev / "notes.md").write_text("same")
        self.run_mail()
        (self.dev / "notes.md").write_text("same")
        self.run_mail()
        self.assertTrue((self.dev / "sorted/duplicates/notes.md").exists())
        self.assertEqual(len(self.drafts()), 1)

    def test_recent_partial_and_oversized_deliveries_wait(self):
        (self.dev / "fresh.md").write_text("x")
        self.settings = replace(self.settings, settle_seconds=3600)
        self.assertIn("still changing", self.run_mail()[1])
        self.settings = replace(self.settings, settle_seconds=0, max_delivery_mb=0)
        code, log = self.run_mail()
        self.assertEqual(code, 1)
        self.assertIn("not routed", log)
        self.assertTrue((self.dev / "fresh.md").exists())
        self.settings = replace(self.settings, max_delivery_mb=1)
        (self.dev / "upload").mkdir()
        (self.dev / "upload/big.part").write_text("x")
        self.run_mail()
        self.assertTrue((self.dev / "upload").exists())

    def test_symlinks_are_neither_routed_nor_copied(self):
        secret = self.tmp / "outside"
        secret.write_text("do not copy")
        (self.dev / "link").symlink_to(secret)
        folder = self.dev / "proj"
        folder.mkdir()
        (folder / "inner").symlink_to(secret)
        (folder / "real.md").write_text("real")
        self.run_mail()
        payload = next((self.repo().inbox / "processed").iterdir()) / "payload/proj"
        self.assertEqual(sorted(p.name for p in payload.iterdir()), ["real.md"])
        self.assertTrue((self.dev / "link").is_symlink())

    def test_an_unwritable_folder_is_delivered_and_left_in_place_once(self):
        (self.dev / "web").mkdir()
        (self.dev / "web/a.md").write_text("x")
        real = os.rename

        def rename(old, new):
            if Path(old) == self.dev / "web":
                raise PermissionError("not group-writable")
            real(old, new)

        with mock.patch.object(router.os, "rename", rename):
            code, log = self.run_mail()
            again = self.run_mail()[1]

        self.assertEqual(code, 0, log)
        self.assertIn("left in place", log)
        self.assertNotIn("delivered", again)
        self.assertEqual(len(self.drafts()), 1)

    def test_busy_model_leaves_everything_where_it_is(self):
        (self.dev / "notes.md").write_text("x")
        code, log = self.run_mail(FakeModel(routes=[common.Deferred("busy")]))
        self.assertEqual(code, 0)
        self.assertIn("deferred: busy", log)
        self.assertTrue((self.dev / "notes.md").exists())

    def test_repeated_bad_routing_answers_end_in_the_control_plane(self):
        (self.dev / "notes.md").write_text("x")
        model = FakeModel(routes=[common.BadAnswer("nonsense")])
        for _ in range(2):
            self.assertEqual(self.run_mail(model)[0], 1)
        self.assertEqual(self.run_mail(model)[0], 0)
        self.assertEqual(len(self.drafts("traction-control")), 1)

    def test_dry_run_changes_nothing(self):
        common.ensure_mailboxes(self.repo("traction-control"))
        (self.dev / "notes.md").write_text("x")
        messages = []
        router.route(
            self.settings,
            self.repos,
            {},
            self.fail,
            model=FakeModel(),
            log=messages.append,
            now=time.time(),
            dry_run=True,
        )
        self.assertIn("would route to widget", "\n".join(messages))
        self.assertTrue((self.dev / "notes.md").exists())


class InboxTests(MailCase):
    def test_related_deliveries_are_drafted_together_and_nothing_is_written_yet(self):
        (self.dev / "a.md").write_text("part one")
        (self.dev / "b.md").write_text("part two")
        before = None
        model = FakeModel(drafts=[items(item(sources=("M1", "M2")))])
        common.ensure_mailboxes(self.repo())
        before = self.backlog()

        self.run_mail(model)

        drafts = self.drafts()
        self.assertEqual(len(drafts), 1)
        self.assertEqual(len(drafts[0]["deliveries"]), 2)
        self.assertEqual(self.backlog(), before)
        group, entry = self.todo.entries[0]
        self.assertEqual((group, entry["repo"], entry["requires_human"]), ("util", "widget", "yes"))
        self.assertIn(f"[review:{drafts[0]['id']}]", entry["title"])

    def test_files_dropped_straight_into_an_inbox_are_processed(self):
        common.ensure_mailboxes(self.repo())
        (self.repo().inbox / "idea.md").write_text("an idea")
        self.run_mail()
        self.assertEqual(len(self.drafts()), 1)
        self.assertFalse((self.repo().inbox / "idea.md").exists())

    def test_uncovered_deliveries_get_a_manual_item(self):
        (self.dev / "a.md").write_text("1")
        (self.dev / "b.md").write_text("2")
        self.run_mail(FakeModel(drafts=[items(item(sources=("M1",)))]))
        titles = [d["title"] for d in self.drafts()]
        self.assertEqual(len(titles), 2)
        self.assertIn("by hand", titles[1])

    def test_an_item_naming_a_delivery_covers_it_and_labels_are_removed(self):
        (self.dev / "a.md").write_text("1")
        (self.dev / "b.md").write_text("2")
        named = item(sources=("M1",))
        named["detail"] = "Merge a.md (M1) and M2 (b.md) into the docs. Sources: M1, M2 and M3."
        self.run_mail(FakeModel(drafts=[items(named)]))
        drafts = self.drafts()
        self.assertEqual(len(drafts), 1)
        self.assertEqual(len(drafts[0]["deliveries"]), 2)
        self.assertEqual(drafts[0]["detail"], "Merge a.md and b.md into the docs.")

    def test_a_pending_item_absorbs_related_work(self):
        (self.dev / "a.md").write_text("1")
        self.run_mail()
        (self.dev / "b.md").write_text("2")
        merged = item("Build both things", target="D1")
        self.run_mail(FakeModel(drafts=[items(merged)]))

        drafts = self.drafts()
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["title"], "Build both things")
        self.assertEqual(len(drafts[0]["deliveries"]), 2)
        self.assertEqual(len(self.todo.entries), 1)
        self.assertIn("Build both things", self.todo.entries[0][1]["title"])

    def test_repeated_bad_answers_end_in_a_manual_item(self):
        (self.dev / "a.md").write_text("1")
        model = FakeModel(drafts=[items()])
        for _ in range(2):
            self.assertEqual(self.run_mail(model)[0], 1)
        self.run_mail(model)
        self.assertIn("by hand", self.drafts()[0]["title"])

    def test_model_text_is_flattened(self):
        (self.dev / "a.md").write_text("1")
        hostile = item("Evil\n## Done <!-- inbox:x --> `rm`")
        self.run_mail(FakeModel(drafts=[items(hostile)]))
        title = self.drafts()[0]["title"]
        for forbidden in ("\n", "<", "`"):
            self.assertNotIn(forbidden, title)

    def test_the_control_plane_is_told_about_new_projects(self):
        (self.dev / "a.md").write_text("1")
        model = FakeModel(routes=[route_answer("new-project", "orbit")])
        self.run_mail(model)
        self.assertIn("control plane", model.prompts[-1])
        self.assertIn("Proposed project: orbit", model.prompts[-1])

    def test_secrets_are_not_shown_to_the_model(self):
        folder = self.dev / "proj"
        folder.mkdir()
        (folder / "client_secret_1.json").write_text('{"x": "hidden-file-value"}')
        (folder / "config.yaml").write_text("password: hunter2hunter2\n")
        with zipfile.ZipFile(folder / "a.zip", "w") as archive:
            archive.writestr(".env", "VALUE=hidden-member-value")
            archive.writestr("README.md", "zip readme")
        with tarfile.open(folder / "b.tar.gz", "w:gz") as archive:
            archive.add(folder / "a.zip", arcname="notes.txt")
        (folder / "broken.zip").write_text("not a zip")
        with zipfile.ZipFile(folder / "doc.docx", "w") as archive:
            archive.writestr("word/document.xml", "<w:p><w:t>docx words</w:t></w:p>")

        content = common.describe(folder, self.settings, 10000)

        self.assertIn("zip readme", content)
        self.assertIn("docx words", content)
        self.assertIn("broken.zip: unreadable", content)
        for secret in ("hidden-file-value", "hunter2hunter2", "hidden-member-value"):
            self.assertNotIn(secret, content)


class ItemStateTests(unittest.TestCase):
    def test_state_follows_the_item_that_holds_the_marker(self):
        def state(text):
            return inbox.item_state(text, "r-1")

        mark = "  <!-- inbox:r-1 -->"
        self.assertEqual(state(f"## Pending\n- [ ] a\n{mark}\n"), "open")
        self.assertEqual(state(f"## Pending\n- [x] a\n{mark}\n"), "done")
        self.assertEqual(state(f"## Done\n- a\n{mark}\n"), "done")
        nested = f"## Pending\n- [x] parent\n  - [inbox:d] added\n  {mark}\n"
        self.assertEqual(state(nested), "done")
        self.assertEqual(state(f"## Pending\n- [x] a\n- plain bullet\n{mark}\n"), "open")
        self.assertEqual(state(f"## Done\n- [x] a\n{mark}\n## Pending\n- [ ] b\n{mark}\n"), "open")
        self.assertEqual(state("## Pending\n- [ ] a\n"), "missing")


class ReviewTests(MailCase):
    def setUp(self):
        super().setUp()
        (self.dev / "a.md").write_text("1")

    def test_clearing_the_flag_writes_the_item_once(self):
        self.run_mail()
        self.clear_flag()
        self.run_mail()
        self.run_mail()

        draft = self.drafts()[0]
        self.assertEqual(draft["status"], "applied")
        text = self.backlog()
        self.assertEqual(text.count(f"<!-- inbox:{draft['id']} -->"), 1)
        pending = text.split("## In Progress")[0]
        self.assertIn("**Build the thing**", pending)
        entry = self.todo.entries[0][1]
        self.assertTrue(entry["title"].startswith(f"[inbox:{draft['id']}]"))
        self.assertNotIn("requires_human", entry)
        self.assertEqual(len(self.todo.entries), 1)

    def test_a_reviewer_edit_is_what_gets_written(self):
        self.run_mail()
        entry = self.todo.entries[0][1]
        draft = self.drafts()[0]
        entry["title"] = f"[review:{draft['id']}] Better title — Better detail."
        entry["priority"] = "P2"
        self.clear_flag()
        self.run_mail()
        self.assertIn("**Better title** (P2) — Better detail.", self.backlog())

    def test_removing_or_finishing_the_to_code_item_dismisses_the_draft(self):
        self.run_mail()
        self.todo.entries.clear()
        self.run_mail()
        self.assertEqual(self.drafts()[0]["status"], "dismissed")
        self.assertNotIn("inbox:", self.backlog())

    def test_an_unreadable_list_changes_no_review_state(self):
        self.run_mail()
        self.todo.down = True
        self.assertEqual(self.run_mail()[0], 1)
        self.assertEqual(self.drafts()[0]["status"], "pending")

    def test_an_extension_is_nested_under_the_existing_item(self):
        self.run_mail(FakeModel(drafts=[items(item("Add more", target="E1"))]))
        self.clear_flag()
        self.run_mail()
        text = self.backlog()
        self.assertIn("  two lines.\n  - [inbox:", text)
        self.assertEqual(len(inbox.parse_backlog(text)), 1)

    def test_a_public_backlog_never_names_a_private_repository(self):
        self.run_mail(FakeModel(drafts=[items(item("Copy hidden-ledger exports"))]))
        self.clear_flag()
        self.run_mail()

        draft = self.drafts()[0]
        self.assertEqual(draft["status"], "pending")
        self.assertIn("private repository", draft["note"])
        self.assertNotIn("hidden-ledger", self.backlog())
        self.assertEqual(self.todo.entries[0][1]["requires_human"], "yes")

    def test_privacy_fails_closed_without_a_registry(self):
        (self.visibility / "public.local.json").unlink()
        problem = common.privacy_problem(self.settings, self.repo(), "harmless")
        self.assertIn("cannot be read", problem)

    def test_command_line_review_approves_rejects_merges_and_reroutes(self):
        (self.dev / "b.md").write_text("2")
        self.run_mail(
            FakeModel(drafts=[items(item("One"), item("Two"), item("Three", sources=("M2",)))])
        )
        one, two, three = [d["id"] for d in self.drafts()]
        self.settings = replace(self.settings, clockwork_url="")

        def review(*args):
            arguments = cli.build_parser().parse_args(["review", *args])
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = cli.review(self.settings, self.repos, arguments)
            return code, output.getvalue()

        self.assertIn("3 item(s) open", review("list", "--repo", "widget")[1])
        review("merge", one, two)
        self.assertIn("Also: Two", review("show", one)[1])
        self.assertEqual(review("approve", one)[0], 0)
        self.assertIn("**One**", self.backlog())
        self.assertEqual(review("approve", one)[0], 1)
        delivery = next(d for d in self.drafts() if d["id"] == three)["deliveries"][0]
        review("reroute", delivery, "--to", "ledger")
        self.assertEqual(next(d for d in self.drafts() if d["id"] == three)["status"], "rejected")
        self.assertTrue((self.repo("ledger").inbox / delivery / "payload").is_dir())
        self.run_mail()
        self.assertEqual(len(self.drafts("ledger")), 1)
        last = self.drafts("ledger")[0]["id"]
        review("reject", last)
        self.assertEqual(self.drafts("ledger")[0]["status"], "rejected")
        for bad in (("merge", one), ("reroute", delivery), ("show", "r-none")):
            with self.assertRaises(common.MailError):
                review(*bad)

    def test_backlog_gains_missing_pieces(self):
        draft = {"id": "r-1", "title": "T", "priority": "P3", "detail": "word " * 60}
        text = inbox.insert_item("# Mine\n", draft, "2026-01-01")
        self.assertIn("## Pending\n\n- [ ] [inbox:2026-01-01] **T**", text)
        self.assertTrue(all(len(line) <= 118 for line in text.split("\n")))
        self.assertEqual(inbox.insert_item(text, draft, "2026-01-02"), text)

    def test_status_reports_old_reviews(self):
        self.run_mail()
        with contextlib.redirect_stdout(io.StringIO()):
            fresh = cli.status(self.settings, self.repos, time.time())
            old = cli.status(self.settings, self.repos, time.time() + 8 * DAY)
        self.assertEqual(len(fresh), 1)  # nothing but the unconfigured archive
        self.assertIn("archiving is unavailable", fresh[0])
        self.assertIn("unreviewed", old[0])


def new_identity(path: Path) -> str:
    """Write a throwaway age identity; return its public key."""
    done = subprocess.run(
        ["age-keygen", "-o", str(path)], check=True, capture_output=True, text=True
    )
    return done.stderr.split()[-1]


@unittest.skipUnless(shutil.which("age") and shutil.which("age-keygen"), "needs age")
class ExpiryTests(MailCase):
    def setUp(self):
        super().setUp()
        self.identity = self.tmp / "identity.age"
        recipient = new_identity(self.identity)
        self.backup = self.tmp / "backup"
        self.backup.mkdir()
        self.settings.archive_dir.mkdir()
        self.settings = replace(
            self.settings,
            archive_backup_dir=str(self.backup),
            archive_recipients=(recipient,),
            archive_identity=str(self.identity),
        )
        # The test folders share one filesystem; the real check has its own test.
        patcher = mock.patch.object(vaults, "_same_filesystem", return_value=False)
        self.same_filesystem = patcher.start()
        self.addCleanup(patcher.stop)
        (self.dev / "pack").mkdir()
        (self.dev / "pack/a.md").write_text("keep me")
        (self.dev / "pack/.hidden").write_text("hidden too")
        os.link(self.dev / "pack/a.md", self.dev / "pack/z-second-name.md")
        self.run_mail()
        self.later = time.time() + 31 * DAY

    def tick(self, name="widget"):
        path = self.repo(name).path / "BACKLOG.md"
        path.write_text(path.read_text().replace("- [ ] [inbox:", "- [x] [inbox:"))

    def finish_work(self):
        """Approve what was drafted, then check it off in the backlog."""
        self.clear_flag()
        self.run_mail()
        self.tick()

    def approve(self):
        self.clear_flag()
        self.run_mail()

    def assert_held(self):
        log = self.run_mail(now=self.later)[1]
        self.assertIn("held for unfinished work", log)
        self.assertTrue((self.dev / "sorted/widget/pack").is_dir())
        self.assertEqual(self.archives(), [])

    def assert_expired(self):
        code, log = self.run_mail(now=self.later)
        self.assertEqual(code, 0, log)
        self.assertFalse((self.dev / "sorted/widget/pack").exists())

    def attention(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return cli.status(self.settings, self.repos, time.time())

    def rewrite_backlog(self, change):
        path = self.repo().path / "BACKLOG.md"
        path.write_text(change(path.read_text()))

    def test_source_files_are_held_while_the_backlog_item_is_open(self):
        self.approve()
        self.assertEqual(self.drafts()[0]["status"], "applied")
        self.assert_held()
        self.tick()
        self.assert_expired()

    def test_moving_the_item_under_done_releases_the_files(self):
        self.approve()

        def move(text):
            start = text.index("- [ ] [inbox:")
            block = text[start : text.index("## In Progress")]
            return text.replace(block, "").replace("## Done\n", f"## Done\n\n{block}")

        self.rewrite_backlog(move)
        self.assert_expired()

    def test_a_finished_item_pruned_from_the_backlog_stays_finished(self):
        self.finish_work()
        self.run_mail()  # the tick is noticed
        self.rewrite_backlog(lambda text: "# BACKLOG.md\n\n## Pending\n")
        self.assert_expired()

    def test_an_unfinished_item_that_disappears_is_held_until_released(self):
        self.approve()
        self.rewrite_backlog(lambda text: "# BACKLOG.md\n\n## Pending\n")
        self.assert_held()
        identifier = self.drafts()[0]["id"]
        self.assertTrue(any("stay held" in line for line in self.attention()))

        self.settings = replace(self.settings, clockwork_url="")
        arguments = cli.build_parser().parse_args(["review", "release", identifier])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.review(self.settings, self.repos, arguments), 0)
            self.assertEqual(cli.review(self.settings, self.repos, arguments), 1)

        self.assertFalse(any("stay held" in line for line in self.attention()))
        self.assert_expired()

    def test_a_queued_delivery_keeps_its_drop_folder_copy(self):
        self.finish_work()
        processed = next((self.repo().inbox / "processed").iterdir())
        os.rename(processed, self.repo().inbox / processed.name)
        inbox.save_drafts(self.repo(), {})

        messages = []
        expiry.expire(
            self.settings,
            self.repos,
            cli.load_state(self.settings),
            lambda: None,
            log=messages.append,
            now=self.later,
        )

        self.assertTrue((self.dev / "sorted/widget/pack").is_dir())
        self.assertIn("held for unfinished work", "\n".join(messages))

    def archives(self, root=None):
        return sorted((root or self.settings.archive_dir).rglob("*.tar.gz.age"))

    def vault(self):
        return vaults.open_vault(self.settings)

    def command(self, *arguments):
        parsed = cli.build_parser().parse_args(["archive", *arguments])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = cli.archives(self.settings, parsed)
        return code, output.getvalue()

    def expire_all(self):
        self.finish_work()
        code, log = self.run_mail(now=self.later)
        self.assertEqual(code, 0, log)
        state = cli.load_state(self.settings)
        return next(n for n, r in state["archives"].items() if r["name"] == "pack")

    def assert_nothing_removed(self, reason):
        code, log = self.run_mail(now=self.later)
        self.assertEqual(code, 1, log)
        self.assertIn(reason, log)
        self.assertTrue((self.dev / "sorted/widget/pack/a.md").is_file())
        self.assertEqual(len(list((self.repo().inbox / "processed").iterdir())), 1)

    def test_unreviewed_deliveries_are_held(self):
        _, log = self.run_mail(now=self.later)
        self.assertIn("held for unfinished work", log)
        self.assertTrue((self.dev / "sorted/widget/pack").is_dir())
        self.assertEqual(self.archives(), [])

    def test_reviewed_deliveries_are_archived_verified_and_removed(self):
        self.finish_work()
        code, log = self.run_mail(now=self.later)

        self.assertEqual(code, 0, log)
        self.assertFalse((self.dev / "sorted/widget").exists())
        self.assertEqual(list((self.repo().inbox / "processed").iterdir()), [])
        self.assertEqual(len(self.archives()), 2)

    def test_archives_are_encrypted_owner_only_and_copied_exactly(self):
        name = self.expire_all()

        copies = self.archives(self.backup)
        self.assertEqual(len(copies), 2)
        for first, second in zip(self.archives(), copies, strict=True):
            data = first.read_bytes()
            self.assertEqual(data, second.read_bytes())
            self.assertTrue(data.startswith(b"age-encryption.org/"))
            self.assertNotIn("pack", first.name)
            self.assertEqual((first.stat().st_mode | second.stat().st_mode) & 0o077, 0)
        self.assertEqual(self.attention(), [])
        listing = self.command("list")[1]
        self.assertIn(f"{name}  dev-share/pack", listing)
        self.assertEqual(self.command("verify")[0], 0)

    def test_an_archive_restores_every_file(self):
        name = self.expire_all()
        out = self.tmp / "restored"

        self.assertEqual(self.command("restore", name, "--to", str(out))[0], 0)

        self.assertEqual((out / "pack/a.md").read_bytes(), b"keep me")
        self.assertEqual((out / "pack/z-second-name.md").read_bytes(), b"keep me")
        self.assertEqual((out / "pack/.hidden").read_text(), "hidden too")
        with self.assertRaisesRegex(common.MailError, "not an empty folder"):
            self.command("restore", name, "--to", str(out))
        with self.assertRaisesRegex(common.MailError, "no such archive"):
            self.command("restore", "../identity.age", "--to", str(self.tmp / "other"))

    def test_the_backup_copy_restores_when_the_first_is_lost_or_damaged(self):
        name = self.expire_all()
        first = self.settings.archive_dir / name
        first.write_bytes(first.read_bytes()[:-20])

        code, log = self.command("verify")
        self.assertEqual(code, 1)
        self.assertIn(f"{name}: archive copy: does not match", log)
        self.assertNotIn("backup copy", log)
        self.assertTrue(any("differ in size" in line for line in self.attention()))
        first.unlink()
        self.assertTrue(any("only in the backup" in line for line in self.attention()))

        self.command("restore", name, "--to", str(self.tmp / "restored"))
        self.assertEqual((self.tmp / "restored/pack/a.md").read_bytes(), b"keep me")
        (self.backup / name).write_bytes(b"ruined")
        with self.assertRaisesRegex(common.MailError, "neither copy"):
            self.command("restore", name, "--to", str(self.tmp / "again"))

    def test_a_missing_backup_copy_is_made_again(self):
        name = self.expire_all()
        (self.backup / name).unlink()
        self.assertTrue(any("no backup copy" in line for line in self.attention()))

        code, log = self.run_mail(now=self.later)

        self.assertEqual(code, 0, log)
        self.assertEqual(
            (self.backup / name).read_bytes(), (self.settings.archive_dir / name).read_bytes()
        )

    def test_a_damaged_archive_is_not_copied_over_to_the_backup(self):
        name = self.expire_all()
        (self.backup / name).unlink()
        (self.settings.archive_dir / name).write_bytes(b"ruined")

        code, log = self.run_mail(now=self.later)

        self.assertEqual(code, 1, log)
        self.assertIn("no longer matches", log)
        self.assertFalse((self.backup / name).exists())

    def test_nothing_is_removed_when_the_archive_does_not_verify(self):
        self.finish_work()
        with mock.patch.object(vaults, "contents", return_value={}):
            self.assert_nothing_removed("nothing removed")
        self.assertEqual(self.archives() + self.archives(self.backup), [])

    def test_nothing_is_removed_without_a_backup_copy(self):
        self.finish_work()
        with mock.patch.object(vaults.shutil, "copyfile", side_effect=OSError("disk full")):
            code, log = self.run_mail(now=self.later)
        self.assertEqual(code, 1)
        self.assertIn("disk full", log)
        self.assertTrue((self.dev / "sorted/widget/pack/a.md").is_file())
        self.assertEqual(list(self.backup.rglob("*.partial")), [])

    def test_nothing_is_removed_until_archiving_is_fully_set_up(self):
        self.finish_work()
        working = self.settings
        other = self.tmp / "other-identity.age"
        new_identity(other)
        for change, reason in (
            ({"archive_recipients": ()}, "no age recipients"),
            ({"archive_identity": ""}, "archive_identity"),
            ({"archive_identity": str(other)}, "cannot be decrypted"),
            ({"archive_recipients": ("age1nonsense",)}, "could not encrypt"),
            ({"archive_backup_dir": ""}, "archive_backup_dir is not set"),
            ({"archive_backup_dir": str(self.tmp / "unmounted")}, "does not exist"),
            ({"archive_dir": self.tmp / "unmounted"}, "does not exist"),
        ):
            with self.subTest(reason):
                self.settings = replace(working, **change)
                self.assert_nothing_removed(reason)
        self.settings = working
        self.same_filesystem.return_value = True
        self.assert_nothing_removed("same filesystem")
        self.assertTrue(any("nothing expires" in line for line in self.attention()))
        self.assertFalse((self.tmp / "unmounted").exists())

    def test_an_unremovable_delivery_is_archived_kept_and_reported(self):
        self.finish_work()
        with mock.patch.object(expiry, "removable", return_value=False):
            first = self.run_mail(now=self.later)[1]
            second = self.run_mail(now=self.later)[1]
        self.assertIn("cannot be removed", first)
        self.assertNotIn("cannot be removed", second)
        self.assertTrue((self.dev / "sorted/widget/pack").is_dir())
        with contextlib.redirect_stdout(io.StringIO()):
            attention = cli.status(self.settings, self.repos, time.time())
        self.assertTrue(any("cannot be removed" in line for line in attention))

    def test_removable_needs_every_folder_writable(self):
        folder = self.tmp / "tree/inner"
        folder.mkdir(parents=True)
        self.assertTrue(expiry.removable(folder.parent, 100))
        folder.chmod(0o500)
        self.addCleanup(folder.chmod, 0o700)
        if os.geteuid():
            self.assertFalse(expiry.removable(folder.parent, 100))

    def test_a_drop_folder_entry_without_a_record_is_never_removed(self):
        self.finish_work()
        stray = self.dev / "sorted/widget/placed-by-hand.md"
        stray.write_text("mine")
        os.utime(stray, (0, 0))
        self.settings.state_file.unlink()  # as for a run that lost, or never had, the records

        self.run_mail(now=self.later)

        self.assertTrue(stray.is_file())
        self.assertTrue((self.dev / "sorted/widget/pack").is_dir())
        with contextlib.redirect_stdout(io.StringIO()):
            attention = cli.status(self.settings, self.repos, time.time())
        self.assertEqual(sum("never expired" in line for line in attention), 2)

    def test_a_delivery_is_held_when_its_repository_cannot_be_seen(self):
        self.finish_work()
        (self.repo().path / ".git").rename(self.repo().path / "git-away")

        _, log = self.run_mail(now=self.later)

        self.assertIn("cannot be checked", log)
        self.assertTrue((self.dev / "sorted/widget/pack").is_dir())

    def test_a_filed_duplicate_expires_too(self):
        self.finish_work()
        (self.dev / "twice.md").write_text("same")
        self.run_mail()
        self.finish_work()
        (self.dev / "twice.md").write_text("same")
        self.run_mail()
        self.assertTrue((self.dev / "sorted/duplicates/twice.md").is_file())

        self.run_mail(now=self.later)

        self.assertFalse((self.dev / "sorted/duplicates").exists())

    def test_nothing_expires_early(self):
        self.finish_work()
        self.run_mail(now=time.time() + 29 * DAY)
        self.assertEqual(self.archives(), [])


class ArchiveSettingsTests(MailCase):
    def test_a_shared_filesystem_is_detected(self):
        self.assertTrue(vaults._same_filesystem(self.tmp, self.root))

    def test_recipients_come_from_a_file_below_the_portfolio_root(self):
        (self.root / "keys.toml").write_text('[scopes.global]\nrecipients = ["age1example"]\n')
        (self.tmp / "identity").write_text("synthetic")
        self.settings.archive_dir.mkdir()
        (self.tmp / "backup").mkdir()
        settings = replace(
            self.settings,
            archive_backup_dir=str(self.tmp / "backup"),
            archive_recipients_from="keys.toml",
            archive_identity=str(self.tmp / "identity"),
        )
        with (
            mock.patch.object(vaults.shutil, "which", return_value="/usr/bin/age"),
            mock.patch.object(vaults, "_same_filesystem", return_value=False),
        ):
            self.assertEqual(vaults.open_vault(settings).recipients, ("age1example",))


class SettingsAndServiceTests(MailCase):
    def test_settings_reject_remote_services_and_unknown_keys(self):
        config = self.tmp / "mail.toml"
        for text in (
            'ollama_url = "https://api.example.com"',
            'clockwork_url = "http://10.0.0.5:5000"',
            "surprise = 1",
            'settle_seconds = "soon"',
            "retention_days = 0",
            '[[sources]]\nname = "Bad Name"\npath = "/x"',
        ):
            config.write_text(text)
            with self.assertRaises(ValueError, msg=text):
                common.load_settings(config)
        common.load_settings(REPO_ROOT / "config/repo-mail.example.toml")

    def _opener(self, handler):
        class Reply(io.BytesIO):
            def __exit__(self, *args):
                return False

        class Opener:
            def open(self, request, timeout):
                result = handler(request)
                if isinstance(result, Exception):
                    raise result
                return Reply(json.dumps(result).encode())

        return mock.patch.object(common, "build_opener", lambda *handlers: Opener())

    def test_model_request_is_local_structured_and_batch_priority(self):
        seen = []

        def handler(request):
            seen.append(request)
            return {"message": {"content": '{"ok": 1}'}}

        with self._opener(handler):
            answer = common.ask_model(self.settings, "s", "p", {"type": "object"})

        self.assertEqual(answer, {"ok": 1})
        self.assertEqual(seen[0].full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(seen[0].get_header("X-ecu-priority"), "batch")

    def test_model_failures_are_classified(self):
        def error(code):
            return HTTPError("http://127.0.0.1", code, "no", Message(), None)

        for result, expected in (
            (error(503), common.Deferred),
            (error(404), common.MailError),
            (URLError("refused"), common.Deferred),
            ({"message": {"content": "not json"}}, common.BadAnswer),
            ({"message": {"content": "[]"}}, common.BadAnswer),
        ):
            with self._opener(lambda request, result=result: result):
                with self.assertRaises(expected):
                    common.ask_model(self.settings, "s", "p", {})

    def test_to_code_client_uses_the_token_and_marks_review_items(self):
        calls = []

        def handler(request):
            calls.append(request)
            if request.data is None:
                return {
                    "csrf_token": "t",
                    "data": {"categories": [{"name": "util", "items": [{"title": "a"}]}]},
                }
            if request.full_url.endswith("add-item") and len(calls) > 3:
                return HTTPError("u", 409, "dup", Message(), None)
            return {"ok": True}

        with self._opener(handler):
            client = common.ToCode("http://127.0.0.1:5000/")
            client.add("unknown", "idea", "t1", "P3", requires_human=True)
            client.add("unknown", "idea", "t1", "P3", requires_human=False)
            client.hold("util", {"title": "a", "repo": "widget"})
            client.delete("util", {"title": "a", "repo": "widget"})

        self.assertEqual(
            [c.full_url.rsplit("/", 1)[1] for c in calls],
            ["code", "add-category", "add-item", "add-item", "update-item", "delete-item"],
        )
        self.assertEqual(json.loads(calls[2].data)["requires_human"], "yes")
        self.assertNotIn("requires_human", json.loads(calls[3].data))
        self.assertEqual(calls[2].get_header("X-csrf-token"), "t")

    def test_main_runs_the_read_only_and_locked_commands(self):
        config = self.tmp / "mail.toml"
        config.write_text(
            f'portfolio_root = "{self.root}"\nstate_file = "{self.tmp}/s/state.json"\n'
            f'visibility_dir = "{self.visibility}"\nclockwork_url = ""\n'
            f'archive_dir = "{self.tmp}/archive"\n'
        )
        needs_attention = ["status", "--check"]  # no archive keys or backup folder here
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(cli.main(["--config", str(config), "init", "--check"]), 1)
            for command in (
                ["init"],
                ["init", "--check"],
                ["status"],
                ["review", "list"],
                ["route", "--dry-run", "--settle", "0"],
                ["process", "--repo", "widget"],
                ["expire", "--dry-run"],
                ["run"],
            ):
                self.assertEqual(cli.main(["--config", str(config), *command]), 0, command)
            self.assertEqual(cli.main(["--config", str(config), *needs_attention]), 1)
        with contextlib.redirect_stderr(io.StringIO()):
            config.write_text("surprise = 1")
            self.assertEqual(cli.main(["--config", str(config), "status"]), 1)


class AuditWiringTests(unittest.TestCase):
    """The daily audit reads exactly the lines ``status --check`` marks for attention."""

    def test_the_audit_counts_attention_lines_and_the_exit_code(self):
        script = (REPO_ROOT / "scripts/portfolio-audit.sh").read_text()
        for needle in ('"attention: "*)', "status --check", "|| MAIL_COUNT > 0 ))"):
            self.assertIn(needle, script)


if __name__ == "__main__":
    unittest.main()
