# Repo Mail

Material reaches the repository that owns it, is turned into backlog drafts by
that repository's inbox agent, and enters the tracked backlog only after review.

```text
drop folders ─┐                                    ┌─► drafts ─► review ─► BACKLOG.md
              ├─► router ─► <repo>/.inbox/ ─► inbox agent         (To Code or command line)
<repo>/.outbox/ ┘                                  └─► processed ─► expiry ─► archive
```

Everything runs from `scripts/repo_mail.py`, on a user timer. Models are
host-local (crew-chief Ollama, `X-ECU-Priority: batch`); both service addresses
must be loopback.

## Mailboxes

Every main checkout under the portfolio root, the control plane included, has:

| Path | Use |
|---|---|
| `.inbox/` | deliveries for this repository; `processed/` and `drafts.json` are the agent's |
| `.outbox/` | files or folders to send; `sent/` holds what has left |

Both hold a `.gitignore` containing `*`, so they need no tracked change, cannot
be committed, and are invisible to `git status`. They are hidden so that package
discovery, test collection and linters do not see delivered files. They are left
out of the local-configuration backup and of K3s image build contexts. `git clean
-x` would delete them.

```bash
python3 scripts/repo_mail.py init            # create or repair them everywhere
python3 scripts/repo_mail.py init --check    # report only
```

## Sending

From inside a repository:

```bash
python3 <repo>/util-repos/traction-control/scripts/repo_mail.py send report.md --to clockwork --note "why"
```

Omit `--to` to let the router decide. `send` refuses a name the router never
picks up: a dotfile, `~$` file, partial-upload suffix such as `.tmp`, `sent`,
`sorted` or `*.route.json`. By hand, put the file in `.outbox/`, with
an optional `<name>.route.json` holding `{"to": "<repository>", "note": "..."}`.
A file put straight into an `.inbox/` is processed by that repository's agent.

## Routing

The router takes each top-level file or folder from the configured drop folders
and from every outbox, once it has been unchanged for `settle_seconds` and holds
no partial upload.

- A route file names the destination. Otherwise a local model picks a repository
  from the catalog, names a new project, or says it is unsure.
- New projects and unsure deliveries go to the control plane's inbox.
- The inbox receives a verified, owner-only copy first. The original then moves
  to `sorted/<project>/` (drop folder) or `.outbox/sent/` (repository). A folder
  the desktop user cannot move stays where it is and is routed once.
- Symlinks and special files are never copied. Identical content from the same
  source is not delivered again: a drop folder files it in `sorted/duplicates/`,
  an outbox under `sent/`. Content addressed to a repository that has not had it
  is delivered.

The router never writes a backlog.

## Inbox agents

One agent runs per repository, with that repository's description, README, open
backlog items and pending drafts as context. It reads a whole batch of new
deliveries together and drafts consolidated items. A draft can be new, add to an
existing backlog item, or absorb into another pending draft.

```bash
python3 scripts/repo_mail.py process --repo <repository> --dry-run
```

The prompts are `config/prompts/repo-mail-router.md` and
`repo-mail-inbox.md`.

## Review

Each draft appears in Clockwork's To Code list as `[review:<id>]` with
**requires human** set, so no unattended agent picks it up.

| Decision | In To Code | Command line (`repo_mail.py review …`) |
|---|---|---|
| Approve | clear *requires human* (edit the text first if needed) | `approve <id>…` |
| Drop | remove the item, or mark it done | `reject <id>…` |
| Combine | — | `merge <keep-id> <other-id>…` |
| Wrong repository | — | `reroute <delivery-id> --to <repository>` |

`review list` and `review show <id>` print drafts with the path of the delivered
files. On approval the item is written under `## Pending` in that repository's
`BACKLOG.md` (or nested under the item it adds to) and re-listed in To Code as
`[inbox:<id>]`, ready for work. The change is left uncommitted for the normal
review and pull-request flow.

For any repository not registered as private, approval is refused when the text
names a private repository or looks like it holds a secret, or when the
visibility registry cannot be read. That check is narrow: **approving an item for
a public repository means its wording will be published once committed**, so read
it for private detail first.

The daily portfolio audit counts drafts older than `review_max_age_days`, blocked
approvals, stuck deliveries, missing mailboxes, unremovable expired items and [archive](#archives) problems:

```bash
python3 scripts/repo_mail.py status --check
```

## Expiry

`retention_days` (default 30) after a delivery is finished with, and once nothing holds it, it is
[archived](#archives): encrypted, compared file by file with the original, and copied to a second
filesystem. Only then is the original removed. This covers processed inbox deliveries, sent outbox
deliveries and drop-folder `sorted/` content.

- In a drop folder only entries the router has a record of are removed. Anything else under `sorted/` is
  left alone and reported by `status`.
- Source files are held while the work that came from them is unfinished: while the delivery is queued, while a
  draft waits for review, and while its item is open in the repository's `BACKLOG.md`. Tick the item (or move it
  under `## Done`) to release them; the item is recognised by its `<!-- inbox:<id> -->` marker, so keep the marker
  when editing or merging items. If an unfinished item disappears from `BACKLOG.md`, the files stay held and
  `status` reports it until you run `review release <id>`. Ticking only the To Code entry releases nothing.
- A delivery is also held while its receiving repository cannot be seen.
- A delivery that cannot be removed in full is archived, left alone and reported.

## Archives

Each expired delivery becomes `<owner>/<year-month>/<key>-<digest>.tar.gz.age`: a compressed tar
stream encrypted with [age](https://github.com/FiloSottile/age) to public recipients, written
identically under `archive_dir` and `archive_backup_dir`. File names carry no delivery names.

- Use the same recipients as the [dataset backups](local-state-backup.md), including an offline
  recovery recipient: if every matching identity is lost, no archive can be read.
- Put both folders on spinning disks ([bulk storage](bulk-storage.md)). Both must already exist and
  be on different filesystems, so an unmounted disk stops expiry instead of misplacing the copy.
  While any archive setting is unusable, expired deliveries are kept and the audit reports why.
- Each run copies any archive that lacks its backup copy, after checking it.
- Archives are never deleted.
- Both copies are on this host. They survive the loss of one disk, not of the machine or the site.

```bash
python3 scripts/repo_mail.py archive list                      # names, owners, original names
python3 scripts/repo_mail.py archive verify                    # decrypt and check both copies
python3 scripts/repo_mail.py archive restore <name> --to <new folder>
```

`restore` uses whichever copy is sound. Original names come from the local state file; without it,
restore by name and look inside. Without this tool:
`age -d -i <identity> <archive> | tar -xzf - -C <empty folder>`. Run `archive verify` and a trial
restore after changing keys or disks, and at least once a quarter.

## Safety boundary

- Delivered content is untrusted. Nothing is executed or extracted to disk, the
  model chooses only from fixed targets and writes short flattened text, and
  nothing it writes reaches a tracked file without review.
- Files with credential-like names are listed but not read, and common secret
  patterns are redacted from excerpts. This is a filter, not a guarantee: do not
  send secrets through repo mail.

## Install

```bash
cp config/repo-mail.example.toml config/repo-mail.local.toml   # drop folders, archives, models
mkdir -p -m 700 <archive_dir> <archive_backup_dir>             # on two different disks
python3 scripts/repo_mail.py init
python3 scripts/repo_mail.py route --dry-run --settle 0         # preview
bash scripts/install_repo_mail_systemd.sh                       # user timer, no sudo
```

Give the unit the `light` class in `~/.config/portfolio-job-guard/config.toml`
(model requests are already arbitrated by the ECU gate). State is in
`~/.local/state/portfolio-mail/state.json`.
