# LESSONSLEARNED.md — Portfolio Control Plane

> Purpose: record durable lessons that should change how future agents work across the portfolio.
> Unlike `CHATHISTORY.md`, this file is tracked and should keep only reusable lessons.

## How To Use This File

- Read this file before repeating setup, publishing, audit, or automation workflows.
- Add lessons that generalize beyond a single session.
- Keep entries concise and action-oriented.
- Do not use this file for transient status updates or full session logs.

## Lessons

### 2026-12-20 — Split an overgrown shared navigation menu without letting renderers drift

When one shared dropdown grows beyond quick scanning, split it by user intent rather than mirroring repository
ownership: local controls, operational tools, and user-facing apps are stable categories even as services move. Derive
the server-rendered bar and published navigation JSON from one grouping model, regenerate the injected chrome from its
control-plane source, and test the increased item count at mobile width so granularity does not create wrapping.

### 2026-11-30 — A test of destructive code must not share any real folder, and expiry must act only on its own records

A throwaway end-to-end run used scratch repositories and state but the real drop folder, then advanced the clock a
month to test expiry: it archived and removed real files. The guard that checked only top-level entries missed the
folder expiry reads. Point every path of such a run at scratch space. The code now removes a drop-folder entry only
when its own ledger records it and the receiving repository can be checked.

### 2026-11-30 — Text a model derives from a delivered file needs a person before it reaches a backlog

Unattended agents execute unflagged To Code items, and most repositories are public. Anything drafted from a file
someone dropped on a share stays in an ignored folder, listed as requiring a human, until it is approved; a
deterministic privacy check then runs before it is written to a non-private repository's tracked file. Draft a whole
batch at once: one item per file produced three times the items, and they overlapped.

### 2026-11-30 — A web upload and an SMB copy do not create the same permissions

File Browser creates folders 0750 by default, so another account in the share group can read a web-uploaded folder but
cannot move or remove it, while Samba's 02770 copies work. Test a share automation with a real upload through each
way in, and make cleanup check that a whole tree is removable before removing any of it.

### 2026-11-30 — A pull-request attribution check has to match the commit hook

The `commit-msg` hook never sees a pull-request title or description. The reusable check in `dot-github` (`scripts/check_ai_attribution.sh`, `attribution-check.yml`) refuses the same `ai_names` line and the same four patterns on the pull request's commits, title, and description. Keep those lines identical; the dot-github shell test diffs them when both checkouts are present. Commit text still drops lines that start with `#`. Pull-request text keeps them, because a leading `#` there is a heading. Callers pin `@main`, so merge the workflow repository before the caller files, or the caller run cannot find the workflow.

### 2026-11-30 — A partial result must not compete with complete ones in retention

`restic backup` exits 3 and still saves a snapshot when it cannot read a file. The wrapper added a note to its message and
went on to `forget --prune`. Skipping that one prune is not enough: a later good run would still treat the partial
snapshot as an ordinary candidate for the week's or month's keeper. Return completeness as data, fail the run, and mark
the partial snapshot so retention groups it apart. Test it against the real tool, with a file that disappears mid-run.

### 2026-11-29 — A wrapper around a CLI needs one test against the CLI's own defaults

`gh api` sends a GET, but switches to POST as soon as `-f` or `-F` adds a field. A settings read
passed `-f ref=...` without `-X GET`, got 404, and reported the file as missing. Its tests mocked the
wrapper and asserted the same wrong arguments, so they passed. The error looked minor while the read
was rare and covered 54 repositories once every repository was read. Pass `-X GET` with fields, give
at least one test a stand-in executable that reproduces the tool's defaults, and treat a sudden mass
of "missing" findings as a fault in the checker until one is confirmed by hand.

### 2026-11-29 — An automated upgrade must leave every launch path working, and prove it

A daily job upgraded the Playwright client in registered environments and verified each one only against
the containerized browser server. Scripts in one repository also launch a local browser, which needs a
matching browser build that was never downloaded, so the upgrade silently broke their login recovery.
It surfaced two days later, when a weekly credential expired and the fallback could not start, and then
stayed broken for a week because failure notices looked like success notices. When automation upgrades a
client library, install whatever it downloads separately, test every way consumers use it (local launch
as well as remote), restore the old version if any fails, and re-check on each run so later drift is
caught before it is needed. A failure notice must differ from a success notice, reach a channel that
alerts, and keep its own send errors in the journal.

### 2026-11-29 — A finding is not triaged until it reaches the owning backlog

An unattended review summary and a local handoff preserve evidence, but neither
creates executable work. Every confirmed bug-sweep finding must be deduplicated
into the affected repository's canonical `BACKLOG.md`, including severity,
risk, file references, and the missing guard or test. Keep speculative review
notes out of backlogs, and make the sweep's final report account for each
finding's backlog disposition.

### 2026-11-26 — Invalidation and multi-step writes must survive work already in flight

Clearing a cache does not cancel a background refresh that has already read the
old state: that refresh can land afterward and make a completed write appear not
to have happened. Fence refresh results with an invalidation generation under
the same lock, and test the ordering with events. Likewise, a remote operation
implemented as two writes is not atomic merely because calls are serialized. If
the second write can fail, either use one provider operation, compensate the
first write, or report and reconcile the partial result; never tell the user
that nothing changed.

### 2026-11-24 — A removed worktree stays in the untracked portfolio index

The workspace-root and `util-repos/` `AGENTS.md` files are not Git repositories. Deleting a worktree directory does not remove its table row, and a prose count of repositories stays wrong until the rows are recounted. After a worktree goes away, delete its row in both indexes and set the count to the number of remaining rows. Do not list a linked worktree as its own repository.

### 2026-11-24 — Keep the user journal out of the daily portfolio audit

A check that has to read `journalctl --user` over a month does not belong in
`scripts/portfolio-audit.sh`. On this workstation that scan took about 40
seconds. Keep the daily pass on something that only reads the local registry
(`resource_limits.py check --no-journal`) and put the peak comparison on its
own weekly timer. Set `RESOURCE_LIMITS_WITH_JOURNAL=1` only when a single audit
run should include the warnings.

### 2026-11-20 — Never hand-edit a version to stay current

A hard-coded CI Python list, a pinned base image and an un-patched host all fail the same way: nobody notices the
drift. 39 repositories carried a literal `python-versions` list and 22 still declared a `requires-python` floor
(3.10) that went end of life on 2026-10-31. Give each layer one owner that resolves the version (`auto` /
`auto-edges` in `dot-github`, the rotation in `windshield`), verifies every supported combination in a throwaway
instance before promoting, and alerts on failure. When a verification matrix widens it finds real breakage (Playwright
1.65's driver needs `libatomic1` on `python:*-slim`). See `docs/auto-upgrades.md`.

- **Restarting a systemd service kills every process it started, including ones you meant to outlive it.** A tmux server first created by a web service's "Open" action lived in that service's cgroup, so `systemctl --user restart` closed every web-terminal window and the agent shell running in one. Start long-lived children in their own transient scope (`systemd-run --user --scope`, falling back to a plain start when there is no user manager), and check `/proc/<pid>/cgroup` before restarting a service you or an agent are working inside. Keep tests from depending on the host having `systemd-run`: stub the scope helper in `conftest.py`, because CI runners have a user manager and a developer shell may not.
- **Sunday Secret Scan `not in gzip format` is a failed Gitleaks download.** The weekly jobs start together and the GitHub release CDN sometimes returns HTML instead of the archive. `tar` then fails before gitleaks runs. Retry the download, reject a body that is not a tar archive, and sleep a short random time on `schedule`. The live shared workflow is `casonk/.github/.github/workflows/secret-scan.yml`; inline workflows and `docs/templates/secret-scan.yml` must keep the same install step.

- For a personal GitHub account, Actions Runner Controller scale sets are
  repository-scoped; its current API-auth guide supports a fine-grained token
  with only repository `Administration: read/write`. Keep each pilot token
  restricted to its repository, use zero idle and one ephemeral job runner,
  and leave fork/untrusted pull-request workflows on GitHub-hosted runners.
  ARC runner pods are containers rather than a VM security boundary, so place
  the service in a dedicated KVM-backed VM and never expose host sockets or
  host paths to jobs. For Azure estimates, include resources that keep billing
  after VM deallocation (such as managed disks and public IPs): Azure budgets
  alert but do not cap spend, so use an explicit teardown boundary for
  short-lived pilots. When using the Azure CLI container with a host-mounted
  config directory, verify the CLI-created files are owner-only; the container
  can otherwise leave its cache/config files world-readable. Recheck before
  each use because later CLI commands can create new 0644 files; fail closed
  and restore owner-only modes before mounting the cache.
- Azure free-account enrollment is a user-led signup and identity-verification
  flow, not a CLI subscription-creation shortcut. It can require phone and
  payment-card verification, and trial eligibility is not guaranteed. Never
  request payment details in chat; have the account owner complete signup in
  Microsoft's portal, then verify the resulting subscription through CLI.
- Azure regional VM SKU listings do not guarantee deployment capacity:
  `what-if` can reject an otherwise listed size. If selecting a comparable
  alternative, verify architecture and memory, refresh the retail estimate,
  and obtain approval for the revised plan before provisioning. When several
  rootless Podman containers use the same owner-only Azure CLI config, avoid
  concurrent `:Z` mounts, which can race SELinux relabeling. Prefer mounting
  the config read-only and copying it to an ephemeral container directory via
  `AZURE_CONFIG_DIR`; Azure CLI still needs writable command logs and state.
- k3s installation can return before its API has registered a node. Do not
  treat an empty successful `kubectl get nodes` as health; wait for at least one
  node and its `Ready` condition with a bounded timeout. Make setup scripts
  safe to rerun so a readiness check does not needlessly reinstall software.
  Azure VM Run Command can report provisioning succeeded even when the guest
  script exited nonzero; have the guest emit an explicit exit-status marker
  and validate it in the caller instead of trusting the CLI exit code.
- On an existing k3s cluster, adding `secrets-encryption: true` and restarting
  may leave the config identity-only and report encryption disabled at stage
  `start`. Wait for the node's encryption annotation to settle, use
  `secrets-encrypt rotate-keys` from `start`, and verify `Enabled`,
  `reencrypt_finished`, and matching server hashes before storing credentials.
  When invoking Helm against k3s, explicitly set
  `KUBECONFIG=/etc/rancher/k3s/k3s.yaml`; otherwise it may try
  `localhost:8080`.
- A Kubernetes NetworkPolicy manifest is not proof of isolation. Before
  dispatching trusted workflow code, run a pod with the exact runner labels and
  verify required public HTTPS/DNS works while node, API, metadata, and private
  network destinations fail. Keep the scope as narrow as ARC's runner labels,
  and document if public egress is broader than an FQDN allowlist.
- Cross-repository contract tests should compare the exact subset owned by the
  component under test, while separately asserting every owned item exists in
  the broader registry. Unrelated valid entries in a shared registry should
  not break a consumer's contract.
- Do not pass PATs or other credentials through Azure VM Run Command: command
  payloads and results belong to the cloud control plane. When explicitly
  authorized, transfer a credential over verified SSH directly to the
  encrypted Kubernetes Secret, pipe it through stdin rather than arguments or
  files, and remove temporary SSH access and keys immediately.
- ARC GitHub App authentication mints short-lived installation tokens, but the
  App's RSA private key remains a long-lived credential. Verify that the App
  can be installed for the target account/repository and pass a runner smoke
  test before relying on this mode; for personal-account repositories, GitHub's
  ARC guide currently directs App creation under an organization.
- A successful Azure browser sign-in does not prove Azure Resource Manager
  access. When Azure CLI returns `AADSTS530035`, inspect the tenant security
  defaults or sign-in policy for that exact event in Entra sign-in logs; do not
  create another billed subscription to work around an authorization block.
- A headless Azure CLI container may not be able to launch the host browser and
  can fall back to device-code login. When that flow is blocked by tenant
  policy, authenticate with Azure CLI on a browser-capable host instead of
  repeating login attempts from the container.
- Replacing an Actions Runner Controller credential updates the Kubernetes
  Secret only. Recreate the listener pod afterward, then confirm it polls
  GitHub, because the running listener keeps the previous credential until it
  starts again.
- Do not set a self-hosted scale set's maximum from the GitHub-hosted runner
  allowance. That allowance meters hosted compute and hosted concurrency.
  Self-hosted runners do not draw on it, and the pilot VM only has capacity
  for the configured maximum of one job.
- Create and delete the Azure runner pilot with
  `scripts/azure_runner_stack.sh`. Stopping the VM, or deleting only the VM,
  leaves the disk and public IP billing because the OS disk detaches.
  `destroy` removes the resource group. Keep Terraform state in the
  owner-only XDG state directory and never in Git. Trim the SSH public key
  for a new VM, and ignore `admin_ssh_key` after import: the deployed key
  was stored with a trailing space, so planning the trimmed key proposes an
  authorized-keys update. `apply` must refuse a plan that replaces an
  existing resource unless that replacement is intentional, and a failed
  `adopt` must restore the previous state: a partial state that contains
  only the resource group would delete the disk and public IP on destroy.
  Ignore resolved image-build drift so a refresh does not plan a VM
  replacement. Terraform does not install k3s or the runner controller.
- GitHub Actions has two switches. The repository-level `enabled` flag is what a
  pause changes, but GitHub also sets individual workflows to
  `disabled_inactivity` after 60 days without activity, and a repository-level
  re-enable does not clear that. Use `scripts/actions_switch.py` rather than a
  one-off loop: `enable` clears both, and `disable` records the reason so
  `check` can tell a deliberate pause from one that was forgotten after the
  month turned over. The billing usage report needs the `user` token scope; a
  token without it gets 404, not 403. Read it per runner type and per
  repository: public-repository minutes are listed at full price and then
  discounted away, and a macOS minute counts ten against the allowance, so a raw
  sum is wrong in both directions (October 2026: 6,590 raw, 13,348 weighted
  over every repository, 2,013 over private ones against the 2,000 allowance).
- A privacy refactor that replaces a tracked private checkout path with a
  neutral placeholder is an operational migration, not only a code cleanup.
  Update ignored host manifests and installed service environments in the same
  rollout, restart the consumer, and probe it against the real producer
  artifact; otherwise a healthy service can silently fall back to the
  placeholder and report missing data.
- Treat a cross-repository virtual-environment upgrade as a live service
  cutover. Stop every dependent service and timer, preserve the old environment
  outside the checkout, and create the replacement at its final path because
  virtual environments embed absolute interpreter paths and are not safely
  relocatable. Reinstall from declared/local dependencies, assert both the
  runtime version and `sys._jit.is_enabled()` when JIT is intended, run each
  repository's own suite, then verify effective systemd `ExecStart`/environment
  values and loopback health before restoring schedules. Keep the distro-owned
  system interpreter unchanged and use reversible per-user drop-ins for units
  that previously bypassed their repository environment.
- A portfolio runtime-upgrade sweep must validate dependency resolution and
  package builds separately from running source-tree tests: a green suite can
  coexist with an unbuildable `pyproject.toml`, an undeclared local dependency,
  or a declared dependency that has no wheel/source support for the new runtime.
  For Unix-socket and owner-only-path tests, use a deliberately short,
  owner-only pytest `--basetemp` below `$XDG_RUNTIME_DIR`; `/tmp` can trigger
  security guards, while long pytest paths can exceed `sockaddr_un`. Re-run
  socket-dependent failures with normal local socket permissions before calling
  them runtime regressions.
- A vault that reports "not readable" is usually a file-permission change, not
  a locked database or a bad password. A sync service running as another account
  can rewrite a KeePass file so it is owned by that account with no ACL entry for
  the login, which breaks every consumer at once (SSH key loading, mail
  listeners, provisioning). Run `auto-pass check-access` first; the portfolio
  audit reports it as "vault access". `--fix-acl` adds a default ACL entry on a
  directory you own so later rewrites stay readable, but repairing the current
  file owned by someone else needs a `sudo setfacl` the user must run. The
  provisioning allowlist is per repository and the caller is inferred from the
  working directory, so run `provision-get` from the repository that holds the
  grant.
- Treat portfolio Git signing as a two-layer credential rollout. Generate a
  distinct passphrase-protected key per catalog-managed checkout, keep its
  passphrase and armored backup in `auto-pass`, and store only the fingerprint
  plus wrapper context in repository-local Git config. Register only exported
  public keys with the Git host using the minimal key-management scope; compare
  key IDs first and make both rollout and registration safe to rerun. A local
  signing probe proves cryptographic operation, while hosted Verified status
  remains a separate public-key registration check.
- Before landing a long-lived uncommitted working tree, rebase it onto the
  current default branch and diff the result for *removals*, not just
  additions. A working copy that drifted behind silently reverts work merged
  since (tests, docs, lessons, backlog entries) and still passes its own test
  suite. Ship only the files and hunks that belong together, from a clean
  worktree, and restore anything the diff deletes that the change did not mean
  to delete.
- Runtime artifacts and generated files must be removed from the Git index as
  well as the working tree. A stale `__pycache__` or compiled `.pyc` entry is a
  tracked repository gap even when the filesystem copy is deleted, and the
  quality check reads the index rather than the live directory state.
- Scheduled cross-repository diagram publication must use the authoritative
  visibility registry and portfolio catalog, render in an isolated clone, and
  stage only generated diagram paths; never let the scheduler write into a
  potentially dirty source checkout or push directly to its default branch.
- Portfolio catalog initialization can encounter registered Git linked
  worktrees in an otherwise valid workspace. Skip those only through an
  explicit init option, and have scheduled automations skip catalog paths
  without a materialized local checkout before contacting GitHub.
- Distinguish real scheduler regressions from environment-gated jobs. Services
  like `pf-weekly-refresh.service` and the `pf-intraday-snapshot@*.service`
  were not broken at the systemd layer: their browser/OAuth steps failed because
  the host lacks a usable X server and interactive TTY flow for Playwright and
  Schwab OAuth. The correct response is to fail fast with a clear environment
  error or to run the job in a headed/session-aware context, not to assume the
  timer or service manager is broken. Conversely, the weekly blog wrapper was
  actually fixed by validating the real Codex exec path and installing the
  service-local SSH key instead of falling back to the personal GitHub key.

### 2026-11-02 — Closing coverage gaps

- **Go by risk, not by percentage.** Codecov ranks files by missed lines, but the lines worth
  covering first are the ones that rewrite or remove data (merge, restore, delete, prune) and
  the failure branches of helpers whose job is to fail correctly. A test helper that fails to
  fail is a silent bug in every suite that uses it. Assert what happened to the data, not that
  a function ran; use temporary directories and a stub for the scanner or provider so a test
  can never touch a real session.
- **Mutation-check the new tests, then act on every miss.** Break the code in specific ways
  (drop a guard, make a bound exclusive, keep the wrong item, let a dry run delete) and confirm a
  test fails. The first round missed about a fifth, and each miss was a real gap: a defence-in-depth
  layer cannot be isolated with an input that trips both layers, so test the input only the outer
  one refuses (a path with `..` that would resolve harmlessly); a manifest whose folder and provider
  disagree is refused by the folder check, so file the bogus provider under its own folder to
  isolate the provider check; and a guard reached only through a version-dependent side effect
  (`rglob` follows symlinks before Python 3.13) must be called directly. A mutation that survives
  because Python cleans up for you (`TemporaryDirectory` on garbage collection) is a weak
  mutation: keep the object alive and retry.
- **Tests find real bugs in error handling.** `rotate()` caught `OSError` and `ValueError`, but a
  helper it calls raises the module's own `SessionActionError` for a symlinked trash folder, so one
  suspect entry aborted rotation of the whole trash. When an `except` lists built-in exceptions,
  check which domain exceptions the calls inside can raise.
- **`git add -A` after a coverage run stages `.coverage`.** Add `.coverage`, `.coverage.*`,
  `coverage.xml` and `htmlcov/` to `.gitignore` when coverage is switched on, and look at the staged
  file list before committing.
- **Run mutation checks with `PYTHONDONTWRITEBYTECODE=1`.** Python reuses a cached `.pyc` when the
  source's size and modification second match. A mutation that swaps two arguments keeps the size,
  and restoring the file within the same second leaves the mutated bytecode in place, so the next
  run fails against code that is no longer there. It looks like a flaky test and can make a later
  result unreliable in either direction. Disable bytecode writing and clear `__pycache__` first.
- **Run the suite on the oldest supported Python before pushing.** `podman run python:3.10` against
  the checkout needs no install. Strict `parse_qsl` rejected an empty query string before 3.11, so
  the most basic request to an endpoint was a 400 on a version the package claimed to support, and
  only the oldest CI leg could see it. The matching test failed on the old code, which is what
  proves a test is aimed at the bug.
- **A refusal test that only asserts the exception type can pass for the wrong reason.** An
  invalid-input case failed on an earlier field, so the guard it was written for never ran and the
  mutation that removed it survived. Assert the message, or check with the coverage report that the
  guard's own line was reached.
- **Treat coverage of an untrusted-input path as a security review.** A file tool confined a
  language model to its allowed directories with `path.startswith(prefix)` on the raw string, so
  `<allowed>/../x` and `<allowed>-other/x` both passed, for writes as well as reads. Resolve the
  path and each allowed root, compare by whole components, and refuse an embedded NUL. Writing the
  escape as a test is what exposed it. A fix that tightens what a setting means (a directory, not a
  text prefix) belongs in its own pull request and in the changelog, not inside a test-only one.
- **Stub the credential and CLI lookups, not just the network.** A provider that resolves an API key
  by running the password manager, or probes login state by running a vendor CLI, will do exactly
  that under test. Replace `subprocess.run` at the module under test, in every test of the module,
  and assert the secret never appears in a log line or an error message.
- **Reword synthetic secrets in tests instead of allowlisting them.** A gitleaks rule matches a
  `*_api_key*` assignment with a path-like value even when it is invented. A neutral placeholder
  (`entry-one`) keeps the secret scan strict for everything else.
- **A mutation that makes a test hang can take the whole shell down and leave the source
  mutated.** Removing a loop's exit or a body-size cap turns a test into an endless wait, and the
  tool kills the session (exit 137) mid-run, before the harness restores the file. Run each
  mutation under `timeout -s KILL`, restore with `git checkout -- file` rather than writing the
  saved text back, keep each foreground call under about thirty seconds, run long jobs detached and
  watch their output, and check `git status` for a modified source file after any killed run. A
  hang counts as caught.
- **Look at `git status` before every commit, not only after.** A stash pop can leave a source change
  unstaged next to a staged test, so the commit carries tests for a fix it does not contain; CI then
  fails against the old code. Confirm the staged list names every file the message describes.
- **Pull `main` before measuring coverage or running a baseline.** A scratch clone left on a stale
  `main` reported the number from before the merged work, and nearly became a wrong report.
- **A cancelled job with no steps is a queue timeout, not a failure.** `gh api
  repos/OWNER/REPO/actions/jobs/ID` shows `conclusion: cancelled` and an empty step list. Re-run
  only the cancelled jobs with `gh run rerun RUN --failed`; if the substantive legs passed and the
  change only adds tests, say so when merging rather than waiting indefinitely on a congested
  runner pool.
- **Test a vendored, hash-pinned file once, at its source, and exclude the copies.** A byte-identical
  copy cannot be edited per repository, so measuring it in every consumer only repeats the same
  uncovered lines. Cover it where it lives and omit the vendored path in each consumer's
  `codecov.yml` and `[tool.coverage.run] omit`. A defect found in such a file (a call outside its
  `try` that the docstring says is guarded) is its own change, because fixing it means re-vendoring
  everywhere.

### 2026-11-02 — README badges across the repository suite

- **Ask GitHub how it will treat an image URL before choosing a badge source for private
  repositories.** Render sample Markdown with `gh api markdown -f mode=gfm -f context=OWNER/REPO`:
  a github.com workflow-badge URL comes back untouched (the viewer's browser fetches it with
  their session, so it works in a private repository), while shields.io and codecov.io URLs are
  rewritten to `camo.githubusercontent.com`, an anonymous fetch. So GitHub's own CI badge and
  static shields badges work in private repositories; anything that needs a third party to read
  the repository does not (dynamic shields badges, or Codecov without its graph token).
- **A Codecov graph token is not an upload token.** It is about 10 characters and only draws
  the badge and graph; the upload token is a 36-character UUID. Validate a value for the place
  it is used (here: only URL-safe characters, because it is pasted into a Markdown URL), not by
  copying another token's length rule, which made the first live run fail.
- **A generated block stays true only if something checks it.** Derive it from facts (workflow
  present, license GitHub detects, `requires-python`), fence it with markers, compare it in the
  daily audit with secrets masked so a rotated token is not drift, and skip archived repositories.
  Mutation-testing the suite found a gap: nothing proved that a block someone had moved stayed
  where they put it, because replace-in-place and strip-and-reinsert give the same result when
  the block started under the title.
- **Hand-written badges are often already wrong.** One repository's CI badge pointed at a
  workflow file deleted long ago. A sweep should list hand-made badges and let a person fold
  them in repository by repository; it should not delete blindly, and it should leave badges it
  does not manage (a PyPI badge) in place.

### 2026-11-02 — Adding Codecov through the shared Python CI workflow

- **GitHub expressions have no arithmetic.** `strategy.job-total - 1` made GitHub
  reject the whole reusable workflow ("workflow file issue", no jobs created, every
  caller red) and nothing local can lint it. To act on "the last matrix entry",
  compare `matrix.python-version` with the last element of the versions list in a
  small step and export the result through `$GITHUB_ENV`. Test a change to a shared
  workflow from its branch on a real caller before merging, as the repository's rule
  says, and expect the first attempt to fail at parse time, not at run time.
- **`secrets` cannot be tested in a step `if`.** Expose whether one is set through a
  job-level `env` flag (`HAS_X: ${{ secrets.X != '' }}`) and test the flag. That is
  also what lets a repository adopt coverage before its token exists: the upload
  step is skipped with a notice and the job stays green.
- **Codecov's action v5 and later has no tokenless upload** except for pull requests
  from forks of public repositories. A repository needs the `CODECOV_TOKEN` secret, or
  `use_oidc: true` with `permissions: id-token: write` on the calling job. Starting
  informational (`codecov.yml` with `informational: true`) keeps a new baseline from
  blocking pull requests.
- **Vault access for a script is a path grant, not a password.** The provisioning
  allowlist names which repository may read which entry paths, per vault; grant the one
  exact entry (the Codecov PAT, `codecov/codecov-pat-user` in the `infra` vault), not a
  glob. After editing the allowlist, tell the running daemon to reload (a
  `{"op": "reload"}` request on its socket) rather than restarting it, which would lock
  the vault. Pass a secret to `gh secret set` on its standard input, never as an
  argument, and scrub it from any message the script prints.
- **Keep the root credential in the vault, derive the rest.** Codecov's API returns a
  repository's upload token (`GET /repos/NAME/config/`) to a user PAT, so only the PAT
  needs storing; the per-repository tokens are fetched at push time and never kept. The
  repository detail endpoint does not include the token, and the published OpenAPI
  schema (`/api/v2/schema/`) is the quick way to find which endpoint does.
- **Coverage can break a test that was never wrong under ordinary runs.** Tracing slows
  the code, so a test that measures real time and asserts an exact rounded value (here a
  latency of `0.0`) fails every time under coverage while passing without it, and it can
  pass once in CI by luck. Inject a clock. Reproduce a suspected case by running that
  one test repeatedly with and without `--cov` before blaming the environment.

### 2026-11-01 — Bringing CI back after a month with Actions off

- **Heads have no run, and a push-only `ci.yml` cannot be started.** Commits made
  while Actions was off have no run at all, so "latest run per workflow" looks
  fine while the real head is unverified. Check the run on the head SHA, not the
  last run. Every `ci.yml` now carries `workflow_dispatch:` so a run can be started
  on demand (`gh workflow run ci.yml`); keep it in new repositories.
- **Agent sessions run a newer Python than CI tests.** Local venvs are 3.14/3.15
  while repositories declare `requires-python >=3.10` and CI runs 3.10, so
  `datetime.UTC` (3.11+) and a bare `import tomllib` pass locally and fail only in
  CI's 3.10 job (tradility, crew-chief). Use `timezone.utc`, and `tomllib` with a
  `tomli` fallback declared as a dependency for `python_version < '3.11'` (a
  stdlib-only package guards the import instead). Before pushing, `ast.parse(...,
  feature_version=(3, 10))` every file in the local `python:3.10` image and grep for
  `datetime import .*UTC` and `tomllib`; unit tests there need a dependency install,
  so CI's 3.10 job stays the runtime check. This is now a test: a repository that
  declares a floor below 3.11 carries `tests/test_python_floor.py`, copied unchanged from
  `docs/templates/test_python_floor.py`. Its first run over the portfolio found real
  unguarded `tomllib` imports in four repositories that CI had never exercised. Remember
  that `pre-commit run --all-files` skips untracked files: `git add` a new file first, or
  the lint that CI runs on it is never run locally.
- **`pytest` is not `python -m pytest`.** The console script does not put the repo
  root on `sys.path`, so a test doing `from tests.test_x import ...` collects under
  `python -m pytest` and fails under `pytest`, which is what CI and AGENTS.md run.
  Give `tests/` an `__init__.py` (or stop importing across test modules), and run
  the bare `pytest -q` before pushing.
- **`ubuntu-latest` moves.** It became Ubuntu 26.04, which has no Python 3.9, so a
  repo that still tests 3.9 cannot run `python-ci.yml`. The shared workflow takes
  an optional `runs-on` (and `install-check.yml` takes `operating-systems`); pin
  `ubuntu-24.04` there rather than dropping the declared floor.
- **`gitleaks-action` has no `args` input.** The log says "Unexpected input(s)
  'args'", so a `--baseline-path` passed that way is never applied and a full-history
  scan fails on findings already accepted in `.gitleaks-baseline.json`. The shared
  `secret-scan.yml` runs the CLI over full history with the baseline; the repository
  that hit this now uses it. Twenty-three repositories still carry the older inline workflow (they pass
  today); migrate them as they are touched. A baseline holds redacted findings only:
  generate it with `--redact` and check that no value is in the file.
- **A job registered in Clockwork's `examples/traction-control/` must be classified
  in traction-control's `tests/test_clockwork_launchd_contract.py`.** The contract
  requires that folder to equal the tier installer's `jobs.conf`, except for jobs
  named in `STANDALONE_JOBS`. Hosted CI never sees the test (no sibling checkout),
  so it breaks only in the local pre-commit hook. Run it from a portfolio-shaped
  layout (`<root>/util-repos/<repo>` with shallow clones of the sibling repos): the
  installer refuses symlinks that leave the portfolio root and a scratch clone
  fails for layout reasons, not because the test is wrong.

### 2026-10-26 — Keep service-local SSH and file execution checks separate from the scheduler

- A systemd user job can fail with a git worktree or remote-auth error even when
  the scheduler itself is healthy. Check the exact service environment, SSH
  config, and Git remotes before blaming the timer. For `weekly-blog-agentic`,
  the real issue was the service-specific Git remote path, not a broken timer; the
  service-specific SSH config and `GIT_SSH_COMMAND` were required, and the job
  succeeds when the wrapper is invoked with those environment settings and the
  correct Codex `exec` syntax.
- Browser-heavy finance jobs are not valid checks for scheduler health unless
  they are run in an X-capable, interactive TTY environment. A missing `$DISPLAY`
  or the lack of a TTY is a local execution constraint, not an automation-system
  outage. Treat those as environment prerequisites, and keep the service's
  targeted failure output clear enough to tell the user whether to fix the
  session or the code path.

### 2026-10-24 — Check private site routing, certificate SANs, and backend separately

- When a private hostname fails during TLS but its backend answers locally,
  compare the merged site registry with the live Caddy site blocks and server
  certificate SANs. A repo-owned Caddy drop-in must be registered as
  `ingress = "repo-caddy"` with `access_mode = "shared-mtls"`; a `direct` /
  `vpn-only-direct` entry is omitted from the shared certificate even if a
  sibling UI links to the hostname on port 443. After correcting the ignored
  registry, refresh the server certificate, install the drop-in, restart Caddy,
  and verify with a client certificate. A listening backend or correct DNS
  answer alone does not establish that the HTTPS route works.
- If a push and pull request produce no hosted runs while workflow files and
  workflow states look active, check the repository's Actions permissions.
  `enabled: false` suppresses runs entirely; report local verification
  separately instead of treating absent checks as a pass.

### 2026-10-22 — Evaluate model routers with pre-run evidence and full latency

- A model choosing a coding agent may see only information available before the
  attempt: task instructions, eligible models, test command, and allowed paths.
  Keep historical reference fixes and trial outcomes out of the routing input.
  Gate invalid or low-confidence choices to an eligible fallback, and record
  the decision, confidence, fallback reason, routing time, and full end-to-end
  time. Compare a router against fixed-model baselines on held-out cases at the
  same agent budget; a longer timeout is a separate capability tier.
- On a shared GPU host, enter timing trials through ecu's lease path and
  check for unregistered compute processes after registered consumers yield.
  A memory lease alone does not reserve GPU compute, and a process outside the
  consumer registry can still contaminate a trial. Confirm actual device
  inventory and lease coverage before describing the system as balancing work
  across devices. Register interactive workloads with activity tokens for their
  full lifetime; yield explicitly named background consumers. Keep unattended
  media upscaling background-priority, while user-requested renders enter the
  foreground queue and yield background rendering at a saved chunk boundary.
  Use ecu's current process-based activity schema for GPU work, and
  acquire a separate lease for each render so request priority can change
  between episodes. Do not register a queue coordinator as a consumer of its
  own per-render lease.

### 2026-10-21 — Benchmark historical test adoption without leaking the fix

- For a repository-evolution coding benchmark, prove the old suite passes at
  the before commit, the selected later tests fail against old source, and the
  same suite passes at the after commit. Give agents only the old checkout and
  new test changes; keep the historical source fix out of their working tree.
  Record both commit IDs, selected test paths, test-patch hash, model/runtime,
  time budget, and final test result. Separate tool-use failures and timeouts
  from completed attempts that fail tests before comparing model quality.
- Before spending a full coding-agent budget on a local model, probe one
  structured tool call with the exact installed tag. Some installed models
  return Ollama HTTP 400 for tool calling; others call the named tool with
  malformed arguments. Record that capability separately from test outcomes.
  Prefer historical cases where later tests fail by assertion on old source;
  a collection error gives less precise evidence of behavioral compliance.
- A passing reference commit or CI job proves the code passed tests, not which
  model originally wrote it. Keep origin-model attribution unknown until a
  contemporaneous run record ties an exact model, source change, and passing
  test command together. Record a seeded benchmark pass separately from the
  historical author's identity. Keep that evidence owner-only instead of
  adding per-artifact attribution to tracked portfolio files.
- Derive replay candidates from the visibility registry and catalog, and keep
  generated tasks unreviewed until a disposable old/new/reference preflight
  passes. If catalog initialization finds conflicting checkout remotes, leave
  the ambiguity unresolved; an explicit, registry-verified public checkout
  selection can support a narrower sweep without treating the checkout as a
  valid catalog mapping.
- A broader replay scan should record verified public checkout coverage and
  every registered checkout it skipped. Recheck socket-dependent preflights
  with local socket access before rejecting them: an old suite can fail under
  sandbox restrictions even when the historical test replay is valid. Count
  only the rerun's green-old, assertion-red, green-reference cases as reviewed.

### 2026-10-20 — Preserve SELinux web labels when staging static files

- Copying a report from `/tmp` with `cp -a` preserves its `user_tmp_t` label.
  Caddy can list that file in a served directory but returns HTTP 403 for the
  file itself; an unreadable symlink index falls back to directory browsing.
  Write generated reports directly into the served directory or copy without
  preserving the temporary SELinux context, then run `restorecon` and verify
  authenticated HTTP status and `Content-Type` for the index and report links.

### 2026-10-20 — Benchmark local models against portfolio task outcomes

- Keep inference speed benchmarks and task-quality evaluations distinct. A
  faster model is useful only when it meets the workflow's accuracy and
  failure-boundary requirements on representative, reviewed cases.
- Decision models can route or classify work, while coding agents must be
  evaluated through isolated repository edits and executable tests. Use
  deterministic rules as a baseline, measure false negatives and abstentions,
  and keep consequential actions behind existing policy gates.
- Record model, quantization, runtime version, prompt, dataset version, and
  hardware with each run so changes in a score can be explained.
- Check the complete agent runtime before a benchmark. A reachable Ollama HTTP
  service does not prove a coding CLI can use it; on this host, Codex's local
  provider refused to start without a host Ollama installation even though
  crew-chief's containerized Ollama endpoint was healthy. Use a working local
  agent path and count setup failures separately from model failures.

### 2026-10-20 — Keep chat-directed deletion exact and local

- Match a self-termination request to the exact provider thread ID supplied by
  its environment, and never infer it from a title or current workspace.
  Moving a local transcript to trash does not stop a hosted chat process or
  erase remote records; tell the user to close or delete the hosted chat
  manually, then end the turn. Never describe local removal as chat termination.
- Preserve only category and repository coverage in the dashboard. Rotate
  restorable raw files and metadata-only records under separate policies.

### 2026-10-20 — Review short child sessions without assuming they are disposable

- Persistent subagent sessions can consume tokens and accumulate local storage
  after brief tasks. Prefer existing tools for one-shot checks, carry useful
  child results into the parent, and use `session-control`'s short-subagent
  filter or scoped prune dry run for cleanup review.
- Provider provenance and event timestamps are incomplete: a short span is a
  candidate signal, not proof of process exit or lack of value, and an
  agent-started top-level session may have no subagent label. Keep cleanup
  reversible and apply an age threshold before moving files to trash.

### 2026-10-15 — GitHub repository settings have no file form; guard private repos locally

- A repository's description, topics, and branch rules exist only in the GitHub
  API; no tracked file sets them. Keep them reviewable by declaring them in
  `.github/repository.toml` and applying the merged file with
  `scripts/repo_settings.py apply`, not by editing the GitHub UI.
- On a free personal plan, rulesets and branch protection are enforced only on
  public repositories. Private repositories need the local guard
  (`scripts/install_main_branch_guard.sh`), which only protects machines where
  it is installed: install it on every machine that commits.
- A global `core.hooksPath` hides every checkout's `.git/hooks/`, so the guard
  hooks chain to them explicitly, and `pre-commit install` refuses to run while
  it is set.
- A machine-wide commit guard also hits tests and tools that commit to `main`
  in throwaway repositories, and fixtures often carry literal `github.com`
  remotes; scope it to checkouts with a GitHub remote outside temp dirs.
- Under `set -u`, Bash 3.2 (macOS) treats an empty `"$@"` as unbound; write
  `${1+"$@"}` in hooks that may receive no arguments.

### 2026-10-15 — Reconcile local instructions when a central contribution rule changes

- A file-presence or heading audit cannot detect a repo-level `AGENTS.md`
  rule that contradicts a newer control-plane contribution policy. After a
  central policy change, review each local `CONTRIBUTING.md` and `AGENTS.md`
  on the current default branch together; update contradictory guidance in
  the same repo PR. Keep the disclosure in the designated section and do not
  add per-artifact attribution elsewhere.


### 2026-10-15 — Hand cross-machine operations over as tracked scripts, not pasted loops

- A one-line loop over many repositories, pasted into the Mac's zsh, failed
  with `parse error near '}'`: the terminal wrapped the long line inside a
  brace expansion. Anything the user must run on another machine across many
  repositories belongs in a tracked script in the owning repository (here
  `scripts/realign_rewritten_checkouts.sh`), which discovers repositories
  instead of listing them, so public repositories name no private ones.
- When a clone cannot pull the script yet, run it from the fetched ref with
  process substitution: `bash <(git show origin/main:path/to/script.sh)`.
  Piping into `bash -s` is unsafe for scripts that fetch over SSH, because ssh
  reads standard input and swallows the rest of the script.
- Keep such scripts Bash 3.2 compatible (no `mapfile`, associative arrays or
  `${var,,}`) so they run unchanged on macOS.
- Under `set -o pipefail`, never end a pipeline with `grep -q`: it exits at
  the first match, the writer dies of SIGPIPE (status 141), and the pipeline
  reports failure for a match. The realign script's first release skipped
  every real repository on the Mac as "local-only commits" for this reason;
  its tests used three-commit repositories whose `git log` output finished
  before grep exited. Use `grep ... >/dev/null`, and test with a history long
  enough to keep the writer busy.

### 2026-10-15 — Scaffold age is a review signal, not a content failure

- A baseline file's last commit date or scaffold-style subject cannot prove
  staleness. Compare the content with current code, tags, manifests, and
  exposure boundaries. Stable licenses and shared conduct policies may need
  no edit, while an actively edited unreleased changelog may still omit
  published release history.
- Account-level GitHub defaults can provide contribution, conduct, and PR
  template coverage where a repository has no local copy. A local override
  replaces the inherited default and needs its own content review. An
  explicit “no standing references” in `REFS-PUBLIC.md` is valid; requiring a
  URL would create fake dependencies.
- A disclosure scan of a registered-public repository's local Git index is
  prepublication evidence for that checkout, not proof about the hosted
  default branch. Check `HEAD` and the remote-tracking branch before calling
  a finding a published exposure; legacy pre-rewrite branches can retain old
  names after the public branch is clean.

### 2026-10-15 — A history rewrite is not finished at the force-push

- GitHub keeps serving rewritten-away commits to anyone with a hash, and
  through the read-only `refs/pull/*` refs of earlier pull requests, until
  GitHub Support garbage-collects them. The 2026-10-14 rewrite was reported
  done without queuing that request. Add the purge item to each rewritten
  repository's `BACKLOG.md`, and to the consolidated item here, in the same
  change as the rewrite, and record the old and new hashes in the local
  support-request file rather than in git.
- When stripping commit-message trailers with `git filter-repo`, limit the
  commit callback to the owner's commits (by author email) and to messages
  that actually match, so vendored upstream history keeps its IDs. Then check
  that every branch tip's tree is unchanged and that the commit map has no
  all-zero (pruned) entries.
- Re-anchor a redacted gitleaks baseline with a redacted rescan. A baseline
  written with `--redact` stores `REDACTED`; an unredacted rescan fails the
  finding-set comparison and would publish the matched value.
- `git filter-repo` drops commit signatures, so every GitHub-signed commit
  (web edits, squash merges) gets a new ID even when its message is
  untouched, and loses its Verified badge. Only unsigned commits older than
  the first changed message keep their IDs. Baselines whose findings all sit
  in such commits need no new commit; still run the full-history scan with
  the baseline before pushing, and give Support the full set of old IDs.
- GitHub's email-privacy setting checks the tip commit of each pushed ref. A
  rewritten lightweight tag whose tip carries the private address is refused
  even though the same commit was accepted as part of `main`. Leave such a
  tag on its original commit when that history holds nothing being removed,
  or turn the setting off for one push.
- After a force push, `gitleaks/gitleaks-action` scans the push range from the
  replaced commit, which the checkout no longer has, and fails with a git
  error rather than a finding. Re-run it with `workflow_dispatch` for a full
  scan; repositories on the reusable full-history workflow are unaffected.
- Pull-request descriptions keep "Generated with" footers after the commits
  are cleaned. They are editable in place through the pulls API, so remove
  them in the same pass; no history rewrite is involved.

### 2026-10-14 — History rewrites: verify gitleaks the way CI runs it, and check that the scan still runs

- Before saying a gitleaks change passes, run the workflow's own command:
  full history (`--log-opts=--all`), the repository's config, and the same
  baseline flag. A file deleted from the tip still exists in old commits, so
  removing it from an allowlist brings back every finding in it. A
  terminility change that scanned clean on the tip failed the full-history run
  for exactly this reason.
- When re-anchoring a baseline after a rewrite, a rescan without
  `--baseline-path` also reports matches inside earlier versions of the
  baseline file, which gitleaks skips when the file is passed as the baseline.
  Accept the new baseline only if every old finding (rule, file, lines,
  secret, match) is still present and each extra one sits in the baseline file
  itself. Then rescan with the new baseline until it is clean.
- GitHub turns off scheduled workflows after 60 days with no repository
  activity, and a disabled workflow does not run on push either. Six public
  repositories had Secret Scan in `disabled_inactivity`. After a rewrite, list
  the workflow states (`gh api repos/OWNER/REPO/actions/workflows`), re-enable
  them, and dispatch a full-history run.
- Rewrite in a fresh clone, keep a bundle and filter-repo's `commit-map`, and
  confirm the tip tree is unchanged so local checkouts can move with a mixed
  reset. A checkout that is behind with uncommitted work must not be reset:
  rename its branch to `legacy/…` and create a new `main` from the rewritten
  remote. Delete merged remote branches first, because they keep old history
  reachable.

### 2026-10-14 — A busy-checkout check must ignore what the checking job writes

- An agent job should not start in a checkout where another agent is working.
  Check for agent processes whose working directory is inside the checkout,
  and for recent edits to files Git would see.
- `git status` rewrites `.git/index` whenever cached stat data is stale, so the
  index mtime records the job's own dirty check, not someone's edit. In a live
  run it marked two quiet repositories busy. Use the `HEAD` reflog instead; it
  moves only on commit, checkout and reset.

### 2026-10-14 — Repository quality gates should read the index and use explicit profiles

- A pre-commit repository contract should inspect `git ls-files --stage`, not
  filesystem presence: an untracked baseline file cannot enter the next
  commit, and a required symlink is not a regular document.
- Keep shared checks to tracked baseline files and unambiguously local or
  runtime artifacts. Require `tests/` and CI only through an explicit code
  profile; source-file heuristics classify documentation and operations repos
  as code and create false gaps.
- Treat committed diagram renders as reviewed artifacts. Check that each render
  has a tracked source in the fast gate; use archility's slower audit/render
  workflow for content drift, with deterministic clean-worktree rendering
  before making it a CI failure.

### 2026-09-02 — Remote-access firewall hardening needs an out-of-band recovery path

- Treat firewall, WireGuard, router, SSH, and reverse-proxy hardening as
  remote-access critical. Do not apply or publish automation that can change the
  only management path without a confirmed in-person, console, or alternate VPN
  recovery route.
- Before narrowing firewall zones or port ranges, capture the current live
  reachability matrix: SSH, WireGuard handshake, VPN DNS, HTTPS/Caddy, SMB, and
  any active WebTerm path. Re-check the same matrix after each discrete change
  instead of applying a whole hardening bundle at once.
- Rollback must be tested before the risky apply path is considered complete.
  A rollback script that depends on current interface or zone detection can
  fail after the very drift it is meant to recover from; load saved state first,
  then inspect live state.

### 2026-09-02 — Launchd renderer tests need a Linux `plutil` fallback

- Tests that render macOS launchd plists on Linux should provide a narrow
  `plutil -lint` test double when the real tool is unavailable.
- Keep the fallback inside the test harness and limit it to file-existence
  linting; do not make production renderers silently skip plist validation.

### 2026-09-02 — WireGuard/VPN installer and example conventions (portfolio-general)

Up-integrated from `short-circuit` and `snowbridge`, which maintained these
rules in parallel. Repo-specific phrasing (iPhone/SMB detail in snowbridge, the
generic client in short-circuit) stays in those repos; the general rule lives
here so agents read it once.

- WireGuard peer templates should generate missing key pairs coherently. The
  server private key pairs with the client public key, and the client private
  key with the server public key. When both placeholders for a pair are still
  present, the setup script should generate and write a coherent pair
  automatically instead of failing on a key it is already positioned to create.
- Treat checked-in sample values as incomplete config. Generic placeholder
  detection is not enough when an example uses a realistic sample such as
  `vpn.example.com:51820`. A syntactically valid but unusable config should fail
  with a targeted message rather than quietly proceeding or exporting a
  misleading client artifact. Where a safe mechanical fallback exists —
  substituting the current public IP for a still-sample endpoint — the script
  may apply it automatically but should still warn that a stable endpoint is the
  better final state.
- VPN profile names should describe routing scope, not just transport. A single
  generic WireGuard example blurs two materially different setups: host-only
  access and wider home-LAN routing. Prefer explicit profiles (host-only vs
  wider-LAN) so the intended `AllowedIPs`, forwarding requirements, and firewall
  expectations are visible at the template and installer level.
- Multiple local profiles need distinct local filenames. If two profiles share
  the same ignored local config paths, initializing the second silently
  overwrites the first profile's local state. Default local filenames should be
  profile-specific so users can keep both variants ready at once.
- If a VPN profile advertises DNS, the installer must actually provide a
  resolver on that tunnel address — advertising a DNS IP in the client profile
  is not enough on its own. Prefer a small split-DNS helper over teaching
  clients to browse the raw tunnel IP, and make that helper ignore any
  desktop-only `/etc/hosts` override for the same private name, or it will hand
  VPN clients a bogus `127.0.0.1` answer alongside the real tunnel IP.
- A VPN interface needs an explicit firewalld zone assignment. On firewalld-based
  systems the interface itself must be placed in a zone; otherwise some services
  silently fail because the default zone does not allow them (SMB may work while
  HTTPS and DNS do not). An installer that manages firewalld at all should manage
  both pieces: public ingress on the configured `ListenPort` and the
  interface-to-zone mapping for post-handshake traffic.

### 2026-09-02 — Caddy caches TLS certs in memory; reload does not re-read them (portfolio-general)

Up-integrated from `clockwork` and `wiring-harness`.

- Caddy reads TLS certificate files into memory on startup. `systemctl reload`
  (or `reload-or-restart`) sends SIGHUP, which does a graceful *config* reload
  but does NOT re-read cert files from disk. After rotating or replacing certs,
  always `systemctl restart caddy`.

### 2026-08-30 — Runtime masks must outrank rendered user units in live activation tests

- `systemctl --user mask --runtime` places a mask below a unit subsequently
  rendered into `~/.config/systemd/user`, so it does not reliably block the
  test workload. For a disposable user-manager test, place the `/dev/null`
  mask in `${XDG_RUNTIME_DIR}/systemd/user.control/` after activation, then
  reload the manager and assert the service remains runtime-masked.
- A masked service prevents its timer from being started. Use timers with a
  safely delayed first firing, activate and verify the exact timer set, then
  apply the higher-precedence runtime-control masks before any further test
  action or assertion.

### 2026-08-29 — Completion must reconcile every canonical backlog it satisfies

- A cross-repository implementation can complete an item owned by a different
  repository's canonical `BACKLOG.md`. Before reporting the work complete,
  update that originating backlog and its local handoff; otherwise a portfolio
  rollup reintroduces already-landed work as a new priority.
- Use Clockwork's shared To Code list to add and track portfolio backlog work,
  tagged with the repository family and exact repo. It is a coordination view,
  not a write-through replacement for each repo's canonical `BACKLOG.md`;
  reconcile both when the work is completed.
- Re-render the local portfolio index after merged work and registry changes.
  Its fail-closed generation check exposes stale owner-local catalog state
  before a misleading aggregate view is used for triage.

### 2026-10-20 — `find /mnt -xdev` never enters the other data disks

- Each disk under `/mnt` (`4tb-m2`, `4tb-sata`, `16tb-sata`, `setup`, ...) is its
  own filesystem, so `find /mnt -xdev` stops at the mount points and reports
  "not found" for files that exist. A search for the user's documents missed
  their private university-applications folder this way.
- List the mounts (`ls /mnt` or `findmnt -l`) and run one bounded `find` per
  disk, with `-xdev` inside each to avoid crossing into nested mounts.

### 2026-10-11 — A locked SSH key should not block a portfolio fetch; rewrite to HTTPS per command

- When every repo fails with `Permission denied (publickey)`, check for a
  missing agent (`SSH_AUTH_SOCK` unset) before suspecting GitHub access. The
  key is passphrase-protected, so a non-interactive session cannot use it.
- `gh` is already the global HTTPS credential helper, so fetch without touching
  remotes or config:
  `git -c url."https://github.com/".insteadOf="git@github.com:" fetch --all --prune`.
- `git worktree add -b <branch> <dir> origin/main` starts from the
  remote-tracking ref, which a failing SSH fetch leaves stale, even right after
  a merge pulled over HTTPS. Fetch over HTTPS first and check
  `git -C <dir> log --oneline -1` before editing, or the branch silently
  starts several merges behind.
- A cross-machine sync must also compare the hosted inventory
  (`gh repo list`) against local clones. Work done elsewhere may live in
  repositories this machine has never cloned, which a local-only ahead/behind
  scan reports as "everything is even."

### 2026-10-11 — Scheduled jobs need a time limit and a look at the machine

- Every scheduled job here was written as if it ran alone. Six heavy ones in
  one overnight window ran a workstation's CPU to 98 C for hours, and a
  benchmark with no time limit sat stuck for 4h40m. Random process crashes and
  an in-memory filesystem checksum failure followed. No single job was wrong.
- Give every timer-driven service a time limit. A oneshot unit with no
  `TimeoutStartSec=` can run forever and nothing will notice.
- Gate heavy jobs on the machine's state, not only on the clock:
  `scripts/job_guard.py` adds a start condition (load, CPU and GPU
  temperature, one heavy job at a time) through systemd drop-ins. Re-run
  `job_guard.py install` after adding or re-rendering scheduled units.
- A monitor must name the sensor it reads. The dashboard showed 28 C during
  that night because it took the first thermal zone, a board sensor, as the
  CPU. Prefer "no reading" to a reading from an unrelated sensor.
- When a filesystem error appears, check on disk before believing it:
  an offline `e2fsck -n` found nothing, so the corruption was in memory. Heat
  and RAM are then the suspects, not the drive.
- If fans are already at full speed, a fan curve is not the fix.

### 2026-10-11 — A stash needs a written inventory, not just a label

- A stash message such as "offline WIP before upstream sync" says when and why
  the stash was taken but not what is in it. Weeks later nobody can tell
  whether it holds unpublished work or disposable output without opening it,
  so stashes accumulate and never get resolved.
- Whenever a stash is created, record in the repo's `CHATHISTORY.md` (and the
  portfolio `CHATHISTORY.md` for cross-repo work): the stash message, the file
  list from `git stash show --include-untracked --stat`, one line per group of
  files on what the change does, whether it is authored work or generated
  output, and the intended disposition (publish, re-apply after sync, or drop).
- Prefer a pushed WIP branch over a stash for anything that should survive.
  A stash is invisible to other machines and to every branch-based audit.
- Keep generated output (rendered diagrams, benchmark reports) out of the same
  stash as authored work so the disposable part can be dropped on sight.

### 2026-08-29 — Portfolio rollups must preserve the canonical-backlog boundary

- Treat each repository's tracked `BACKLOG.md` as the source of work-item text.
  A portfolio view should derive only stable opaque identifiers and safe
  metadata from it; copying raw titles creates a second source of truth and can
  disclose private topology, repository names, or credentials.
- Resolve repository paths and visibility only through the ignored catalog and
  paired registry. A local rollup may display a public slug for a reviewed
  public entry, but private entries must remain immutable IDs. Put any
  operator-reviewed readable summaries in an ignored owner-only map.

### 2026-08-28 — "Is this branch merged?" needs PR status + `git merge-tree`, never `git cherry` or a file diff

- Two obvious tests both give false "unmerged" verdicts and inflate the
  apparent backlog of branches needing PRs:
  - `git cherry origin/main <branch>` marks every commit of a **squash-merged**
    branch as unmerged, because the squash rewrites patch-ids. A one-commit
    branch survives (its patch-id is preserved), but any multi-commit
    squash-merged branch reads as fully unmerged.
  - Comparing `<branch>:file` against `origin/main:file` marks a
    **merged-then-superseded** branch as unmerged, because `main` advanced the
    file *after* the merge. The files differ, but that is main being newer, not
    the branch having pending work.
- In this sweep those two errors turned ~0 real PR candidates into an apparent
  "24 unmerged branches." Every one, on inspection, was already merged, closed
  on purpose, already had a PR, superseded, or throwaway scratch.
- The reliable classification uses two signals:
  1. **PR status is authoritative** where it exists. A merged PR means merged;
     an open PR means already tracked; a *closed-unmerged* PR means someone
     decided not to land it — reopening is a decision, not a cleanup.
  2. **`git merge-tree --write-tree origin/main <branch>`** (git >= 2.38) does a
     real three-way merge with no working tree. Exit 0 with the merged tree
     equal to `origin/main^{tree}` means merging changes nothing — the content
     is already in main (squash leftover or behind-main), i.e. redundant. A
     non-zero exit means the merge conflicts — the branch has diverged from
     main, typically superseded work, and is not a clean PR. Only a clean,
     non-empty merge tree with no existing PR is a branch that genuinely
     warrants a new PR.
- `git merge-tree` is safe to run against a repo another session is using: it
  writes objects to the object database but never touches refs or the working
  tree.
- Tooling: `scripts/branch_inventory.py` implements this and reports clean
  counts (`needs-pr`, `diverged`, `redundant`, `open-pr`, `closed-pr`,
  `merged`). Trust its `needs-pr` count, not a raw ahead-of-main tally. Only
  `needs-pr` should ever be auto-PR'd; `redundant` is safe to delete;
  `diverged` and `closed-pr` need a human.

### 2026-08-28 — A full-history secret scan fails on intermediate branch commits, not just HEAD

- Scrubbing a flagged string from the working tree is not enough when CI runs
  `gitleaks ... --log-opts=--all`. The scan walks every commit on the branch,
  so an intermediate commit that still contains the offending content fails the
  run even though HEAD is clean and the finding no longer exists there.
- This bit a two-commit scrub: commit 1 removed a private repo name but left
  `/mnt/4tb-m2/git/…`, which trips `portfolio-git-workspace-path`; commit 2
  fixed the path. HEAD was clean, but `--all` still found the bad path in
  commit 1, and the baseline only suppresses the *original main* commit's
  fingerprint, never a new branch commit's.
- Fix: squash the branch to a single commit so no intermediate state carries
  the flagged content. `git reset --soft <merge-base>` then one commit, and
  `push --force-with-lease` (safe on your own unmerged branch; force-pushing a
  branch with an open PR updates the PR, it does not close it).
- When you scrub a machine path, remove the pattern the rule matches, not just
  the private name inside it. `portfolio-git-workspace-path` is
  `/mnt/[…]/git/` — dropping the repo name but keeping `/mnt/…/git/` still
  fails; changing `/git/` to `/data/` clears it.
- Renaming a directory referenced by a `.gitleaks.toml` allowlist path breaks
  suppression of the *historical* location. When `license/` became
  `license-server/`, the allowlist path `license-server/keys\.example\.json$`
  no longer matched the pre-rename commits, so the synthetic sample key was
  flagged by the full-history scan. Allowlist by filename, not directory —
  `(^|/)keys\.example\.json$` matches the old and new paths both. Same root
  cause as the machine-path point: a full-history scan sees every past
  location, so allowlists must cover the old one too.

### 2026-08-24 — A gate that resolves gitignored state relative to the repo root fails open inside a worktree

- `check_portfolio_privacy.sh` resolved the visibility registry as
  `${REPO_ROOT}/config/repository-visibility/*.local.json`. The registry is
  gitignored, so it exists only in the main checkout — never in a linked
  worktree. Running from a worktree found no registry, skipped the disclosure
  audit, and printed `operational-path index gate passed`. That is a pass for a
  check that never ran, and private repository names reached tracked files of a
  public repo behind it.
- This generalizes past this one script. Any gate whose inputs are gitignored —
  registries, allowlists, baselines, policy files — silently loses those inputs
  in a worktree, a fresh clone, and CI. Resolve them from the main checkout
  with `git rev-parse --path-format=absolute --git-common-dir` (its parent is
  the main checkout) rather than from the script's own location.
- Never let a skipped check print like a passed one. Where the check genuinely
  cannot run — CI and fresh clones legitimately have no registry, so it cannot
  fail closed unconditionally — say SKIPPED on stderr and state that the run
  proves nothing. Offer an env var that forces fail-closed for callers that
  want it.
- Verify a security gate from the main checkout before trusting a clean result,
  and prefer running it against the index rather than the working tree: this
  audit scans the Git index, so unstaged fixes look like failures and unstaged
  mistakes look like successes.

### 2026-08-24 — Audit every public repository for private names, not just the control plane

- The disclosure audit ran against the control plane alone, because
  `check_portfolio_privacy.sh` passed one `--root`. Every other public
  repository was unaudited, and the sweep that closed that gap found 42 tracked
  files across 10 public repos naming a private repository — including whole
  tracked directories named after private repos under `examples/`.
- A private repository naming itself is not a disclosure. The rule is a private
  name inside a **public** repository's tracked files, so the sweep must know
  each repo's visibility and skip private ones. Skip unregistered repos too:
  fail-closed means unknown visibility is not treated as public.
- Registry completeness is a precondition, not a detail. A repository absent
  from the visibility registry cannot be protected by the disclosure audit,
  because the audit has no basis to know its name is private. Reconcile the
  registry against GitHub with `repository_visibility.py audit` before trusting
  any disclosure result.
- Repository names that are ordinary English words produce noisy matches.
  Confirm a hit by looking at the reference before treating it as a leak.

### 2026-08-23 — Governance lint must be concept-based; exact-string markers manufacture false positives

- `portfolio-audit.sh` checked the AGENTS.md sudo boundary with a literal
  `grep -qF` for one repo's exact sentence. Three repos each carried a correct,
  complete Sudo Boundary section in different words and were reported as gaps
  every run.
- A governance audit that cries wolf is worse than no audit: the standing
  warnings train the reader to skim the output, and the two repos that
  genuinely had no sudo boundary sat in the same list as the three false
  positives.
- `check_security_md.py` had already been written concept-based for exactly
  this reason. The lesson did not transfer to the AGENTS.md check because it
  lived in that one script's docstring rather than here. Applying it produced
  `check_agents_md.py`.
- Check the *rule*, not the *sentence*. For the sudo boundary that means
  requiring both halves — a denial of `sudo` to the agent and a handoff of the
  exact command to the user — in any wording, since a heading alone and a bare
  mention of `sudo` both pass a naive test.
- Scope a check to the repos it can apply to. Local CI verification is only
  meaningful where CI exists, so `check_agents_md.py` gates that check on the
  presence of a workflow rather than holding docs-only repos to it.

### 2026-08-23 — A lesson duplicated verbatim in two repos belongs in the control plane

- Cross-repo duplication is the cheapest available signal that a lesson is
  portfolio-general rather than repo-specific. When the same rule is written
  out in two sibling `LESSONSLEARNED.md` files, neither repo owns it and both
  copies drift independently.
- Detect it mechanically rather than by memory: normalize every repo lesson
  (strip the bullet marker, collapse whitespace, truncate to a stable prefix)
  and look for texts appearing in more than one repo. Ignore the shared
  template header bullets, which are duplicated by design.
- Up-integrate the rule here, then leave the repo-level copy only when the
  repo genuinely narrows it. Do not delete a repo lesson that carries
  repo-specific detail the general form drops.
- `scripts/find_duplicate_lessons.py` runs this detection across the portfolio.
  Restrict it to real repositories: rendered tier overlays copy a repo's
  lessons verbatim and otherwise register as duplicates of their own source.

### 2026-08-23 — Merging to `main` in `casonk/.github` is a portfolio-wide deploy

- Calling repos reference the shared workflows as `@main`, not a semver tag,
  so a merge there takes effect on every downstream repo's next run with no
  further action. Treat those merges as a deploy with portfolio blast radius,
  not as a local change to one repository.
- The same `@main` pinning is why Dependabot does not raise `github-actions`
  PRs in calling repos: they pin no action versions of their own. The single
  Dependabot PR in `casonk/.github` is the only update needed, and every
  caller inherits it.
- After merging a reusable-workflow change, check a downstream repo's next run
  before considering the work done. A workflow that is syntactically valid can
  still break callers that pass inputs the new version no longer accepts.
- Up-integrated from `dot-github`.

### 2026-08-23 — Suppressing stderr without validating the result turns a hard failure into silent wrong output

- `cmd 2>/dev/null` discards the message that explains why a command produced
  nothing. Combined with a substitution like `x=$(cmd 2>/dev/null)`, an
  invalid flag, a missing field, or an auth failure all look identical to a
  legitimately empty result.
- This has now caused real portfolio incidents in both directions: an
  `auto-pass` lookup that returned an empty secret without saying why, and a
  `gh pr list --json <invalid-field>` call in a portfolio sweep that reported
  zero open PRs while an open PR existed.
- Either drop the redirect, or keep it and validate the result explicitly —
  check the exit status and assert the value is non-empty and well-formed
  before acting on it. Never let `2>/dev/null` be the only error handling.
- Up-integrated from `auto-pass`.

### 2026-08-23 — `stat -f` / `stat -c` fallbacks are not portability

- Writing `stat -f ... || stat -c ...` looks like a BSD/GNU fallback but is
  not one. GNU `stat -f` is valid — it queries the *filesystem*, not the file
  — so on Linux the first branch succeeds and returns the wrong data, and the
  fallback never runs. The failure is silent and platform-specific.
- Detect the platform explicitly (`uname -s`, or a capability probe whose
  failure mode is unambiguous) instead of relying on one form erroring out.
- The general rule: a `||` fallback is only safe when the left side *fails*
  on the other platform. If it succeeds with different semantics, the fallback
  is a correctness bug that testing on one OS cannot catch.
- Up-integrated from a private encrypted-store repo; related to the existing
  macOS shell compatibility lesson below.

### 2026-08-23 — Secret scanners must be told that ciphertext is not a leak, and guards must match key shape

- Encrypted payloads tracked on purpose (`payloads/*.age`, packaged bundles,
  sealed exports) trip entropy rules. Allowlist them explicitly in
  `.gitleaks.toml` rather than accepting a permanently red scan or baselining
  each new file as it appears.
- A guard that matches a key's *name* rather than its *shape* is close to
  useless: it fires on prose that mentions the key and misses the value when
  it appears under a different label. Write rules against the literal shape of
  the material (prefix, alphabet, length), not the identifier next to it.
- Allowlisting ciphertext is safe only because the plaintext boundary is
  enforced elsewhere. Keep both halves — never record a plaintext digest
  beside an encrypted payload, since the digest re-leaks what the encryption
  protects.
- Up-integrated from a private encrypted-store repo.

### 2026-08-23 — Auto-fixing pre-commit hooks exit 1 on their first run; re-run before concluding

- `ruff`, `ruff-format`, `trailing-whitespace`, and `end-of-file-fixer` modify
  files and exit non-zero on the run that made the change. That first failure
  is the hooks working, not a lint error. Re-run immediately, confirm exit 0,
  then stage what the formatter rewrote.
- Treating the first exit 1 as the verdict is how formatting reaches CI. Run
  `pre-commit run --all-files && pytest -q` before every commit, including
  docs-only ones — formatting violations turn up in `.py` files touched
  incidentally.
- Hook versions must match the versions CI pins, exactly. A stale local pin
  passes on rules the newer CI version rejects; `ruff` v0.4.4 accepted an
  import order that v0.15.9 failed, because the older pin lacked src-layout
  auto-detection. Keep `.pre-commit-config.yaml` revs in sync with
  `.github/workflows/ci.yml`.
- Where a repo must diverge from the shared config, record why in the config
  itself. The portfolio's one repo still on a Python 3.9 floor drops the
  `black` hook because black 26.x requires >= 3.10; the comment is what keeps
  the divergence from reading as drift.
- Up-integrated from `crew-chief` and `dyno-lab`.

### 2026-08-23 — Shell entrypoints need `shellcheck` in CI, not just successful local execution

- A shell script that runs correctly on the author's machine can still carry
  unquoted expansions, stale locals, and word-splitting bugs that only fire on
  unusual input. Permissive local execution proves nothing about those paths.
- Repos with shell entrypoints should run `shellcheck` in CI and validate new
  wrappers against it before pushing, rather than discovering the failure as a
  blocked push.
- zsh in particular does not word-split unquoted variables the way bash does,
  so a loop like `for r in $REPOS` silently iterates once over the whole
  string. Use an explicit array. This has recurred repeatedly in portfolio
  sweep scripts.
- Up-integrated from `shock-relay`.

### 2026-08-23 — AI assistant session transcripts are secret-bearing; never use real ones as fixtures

- Claude and Codex session files can contain copied logs, credentials,
  personal data, and private absolute paths. They are operational memory, not
  test data.
- Tests that exercise transcript parsing must use minimized synthetic
  fixtures. Do not copy a real session file into `tests/`, even after a
  manual skim — the risk is what the skim misses, and the file is then
  permanent in Git history.
- The same boundary applies to what such tooling exposes: local JSONL can
  reveal token counts, model, cache, and service-tier metadata. Sanitize
  before caching or rendering, and label anything the file cannot actually
  prove as unavailable rather than estimating it.
- Up-integrated from `session-control`; this is the tracked-file counterpart
  of the `CHATHISTORY.md` local-only rule.

### 2026-08-23 — Setup-script placeholder validation must reject realistic-looking sample values

- Checking for angle-bracket placeholders is not enough. An example that ships
  a syntactically valid but unusable value — a well-formed key that is not the
  real key, a routable-looking address that is not the real address — passes
  generic placeholder detection and then fails at runtime with a confusing
  error far from its cause.
- Validate against the *pair*, not the field. When two values must correspond
  (a private key and its matching public key), detecting that both are still
  the shipped sample is the check that matters; either one alone is
  ambiguous.
- Scan active configuration statements, not comment prose. Sample configs
  legitimately mention placeholder tokens in comments, and validating the
  whole file produces false positives that train operators to ignore it.
- Where a safe mechanical fallback exists, apply it and say so, rather than
  failing with a message the operator must interpret.
- Up-integrated from `short-circuit` and `snowbridge`, which carried this rule
  in duplicate.

### 2026-08-23 — Caddy caches TLS certificates in memory at startup

- `systemctl reload` does not re-read certificate files from disk. After
  rotating or replacing a certificate, restart Caddy — a reload leaves the
  previous certificate serving and the change appears not to have taken.
- With Caddy's admin API disabled, a correct file on disk does not prove what
  the live process is serving. Verify from a client against the real endpoint,
  not by inspecting the file.
- Rotating an mTLS leaf does not revoke its predecessor when the ingress
  trusts the issuing CA. Rotation and revocation are separate operations, and
  only the second one removes access.
- Up-integrated from `clockwork` and `wiring-harness`, which carried the
  caching rule in duplicate.

### 2026-08-10 — Gitleaks baselines are pinned to commit SHAs and do not survive a history rewrite

- A `.gitleaks-baseline.json` entry suppresses a finding by *fingerprint*, and
  the fingerprint embeds the commit SHA (`<commit>:<file>:<rule>:<line>`). Any
  history rewrite re-creates every commit under a new SHA, so every baseline
  entry silently stops matching and previously accepted findings all come back.
  The symptom is a Secret Scan that fails without any change to the repository
  contents.
- Regenerate baselines from a **clean clone of the remote**, never from a local
  checkout. A local checkout can still reach pre-rewrite commits through stale
  refs and reflogs, so `--log-opts=--all` there yields a superset — in this
  sweep, exactly double the real count.
- Before accepting a regenerated baseline, diff it against the old one on
  `(RuleID, File, StartLine, EndLine, Secret, Match)`. Identical sets prove
  only the commit anchors moved and that no new secret was quietly accepted.
  Do this unredacted and locally; `--redact` blanks the field the comparison
  depends on.
- `gitleaks/gitleaks-action@v2` has **no way to consume a baseline file**. A
  workflow that runs the action on push/pull_request and the CLI with
  `--baseline-path` only on schedule will pass or fail based on the shape of
  the push rather than the contents of the repo. Run the CLI with the baseline
  on every trigger.

### 2026-08-10 — `pre-commit run --all-files` does not see untracked files

- `--all-files` means all files *known to Git*. New files that are still
  untracked are skipped entirely, so a green local run says nothing about
  them, and they land unlinted the moment they are committed.
- `git add` new work **before** running the hooks, and re-run the hooks after
  staging. Otherwise CI is the first thing to lint the new code.

### 2026-08-10 — Rolling-window defaults plus fixed fixture dates create time-bomb tests

- When production code defaults to a rolling window (`today - 60d`) and a test
  fixture pins a fixed date, the test passes until the calendar moves past the
  window and then fails with no code change. Date fixtures that must fall
  inside a rolling window should be derived from `date.today()`.
- Tests that pass an explicit `since=` are unaffected; the trap is specifically
  tests that exercise the default.

### 2026-08-10 — Platform-specific liveness checks fail open on macOS

- `Path("/proc/<pid>").exists()` is a Linux-only liveness probe. On macOS there
  is no `/proc`, so it reports every process as dead. Where that answer gates a
  delete or prune, the failure mode is silent data loss on the developer's own
  platform while Linux CI stays green.
- Use `os.kill(pid, 0)`, which performs the existence and permission checks
  without delivering a signal. Treat `PermissionError` as live — the process
  exists but belongs to another user.

### 2026-08-10 — Tool-prefixed environment variables can collide with the tool's own config

- `rclone` maps `RCLONE_<FLAG>` environment variables onto its flags, so a
  workflow that pins a release with `RCLONE_VERSION: 1.75.0` makes every
  `rclone` invocation parse it as the boolean `--version` flag and abort.
- Name release-pinning variables so they cannot be read as flags
  (`RCLONE_RELEASE_VERSION`). The same hazard applies to any tool that adopts
  the `TOOL_FLAG` environment convention.

### 2026-08-10 — `skip-install` and `run-pytest` are contradictory in the shared Python CI workflow

- `skip-install: true` suppresses the install step that also provides pytest,
  so pairing it with `run-pytest: true` exits 127 before running a single test.
- A repo that ships scripts and config but still has tests should declare a
  build backend with an empty `py-modules` list rather than skipping the
  install. `pip install -e ".[dev]"` then succeeds without inventing a package
  layout and provides the test runner.


### 2026-07-25 — A portfolio master should be an identity-bound orchestrator, not a Git superproject

- Keep private repository names and checkout layout in ignored owner-only
  control-plane files keyed by immutable hosted repository IDs. Do not expose
  the portfolio through tracked submodules, gitlinks, or duplicate per-repo
  visibility lists.
- Gate the Git index against the active private registry before publication.
  Removing a private name from the current tree does not remove it from Git
  history; any history rewrite is a separate destructive review with backup
  and collaborator coordination.
- Compare the complete hosted inventory with expected checkout paths. Scanning
  only repositories already present locally hides missing clones, while
  scanning only the hosted registry hides local-only repositories.
- Materialization should clone missing repositories atomically and
  synchronization should fetch only clean, identity-matched checkouts. Never
  make `pull`, reset, clean, stash, push, visibility, archive, or deletion part
  of an unattended portfolio sync.
- Repository retirement is an evidence-backed saga: map reverse dependencies,
  restrict visibility if reviewed, archive, cool down, verify backup, and only
  then consider a separately approved manual deletion. GitHub and Git effects
  remain outside any local ACID transaction even after the authority moves to
  a quorum-backed database.

### 2026-07-20 — Offline user-unit verification still needs a runtime directory

- `systemd-analyze --user verify` builds an in-process user-manager model even
  when no live manager is contacted. On systemd 252 it fails before parsing
  units if `XDG_RUNTIME_DIR` is absent.
- In non-booted test containers, create a private mode-0700 runtime directory
  only for the verification command, unset `DBUS_SESSION_BUS_ADDRESS`, retain
  `--user`, and assert that no user bus appears. Do not export the runtime path
  into later activation-refusal checks.
- Disable generators and man-page lookup for deterministic isolated parsing,
  and use `--recursive-errors=yes` so dependency errors affect the exit status.
  `--offline=` is for `systemd-analyze security` in systemd 252, not `verify`.

### 2026-07-19 — Treat Podman machine state and connection selection explicitly

- Inspect an existing macOS Podman machine before starting it. Starting an
  already running machine is an error, and rootful or transitional machines
  should be refused instead of silently repurposed.
- Pass `--update-connection=false` during machine initialization and startup,
  then verify through `podman --connection <name>` so automation does not
  replace an operator's default connection or accidentally test another
  runtime.
- Podman upstream recommends its signed macOS installer; a Homebrew path is
  still useful for unattended repository bootstrap when it is disclosed.
  Gate that path to the formula's current Apple Silicon/macOS 13+ support
  floor. Also disclose that Podman machine's default macOS configuration
  exposes the login user's home directory to the VM.

### 2026-07-19 — Ordinary containers validate rendering, not user-manager activation

- A networkless Linux container is a strong boundary for support-repo cloning,
  exact profile selection, real Clockwork rendering, unit syntax validation,
  and idempotent reruns.
- Do not treat a successful fake `systemctl` call as live activation coverage.
  The installer intentionally refuses `--activate` when no systemd user
  manager is reachable, and that refusal should happen before state or live
  unit files are written.
- Real activation tests need a disposable systemd-booted environment with a
  dedicated non-root user manager. Runtime-mask every managed service before
  enabling timers so validation cannot launch provider-backed workloads.

### 2026-08-16 — Scheduler identity belongs in the shared renderer contract

- When a downstream installer and Clockwork both manage one launchd workload,
  give Clockwork the downstream's explicit label and use Clockwork as the sole
  plist renderer. The web UI, installer, status, and controls must resolve that
  same label or duplicate schedules can be loaded under different namespaces.
- Preserve systemd-only semantics visibly: fixed login delay, jitter, and
  network readiness belong in the reviewed downstream adapter, while direct
  Clockwork rendering of `after`, `wants`, `on_boot_sec`, or randomized delay
  remains fail-closed.
- Launchd `StartInterval` is not a persistent interval timer for sleeping
  laptops. Use a short truthful poll plus locked owner-only state: derive the
  first due time from the actual boot time, keep failed work due behind a
  bounded retry, and advance the real interval only after success. Apply
  jitter and readiness gates only after the due decision.
- Never reparse private environment files in a downstream shell adapter when
  the shared renderer already owns a no-follow, owner-only data loader. When
  that loader wraps `ProgramArguments`, scheduler controls must validate the
  exact inner argv rather than rejecting or broadly trusting Python wrappers.
- A multi-job activation must render and validate the complete candidate set
  before unloading anything. Snapshot every managed artifact and scheduler
  state first, then roll the whole transition back if the nth unload, install,
  enable, or bootstrap fails.
- Launchd's disabled override map has three observable states: absent, explicit
  `false`, and explicit `true`. Do not collapse absent and `false` into one
  boolean during a transaction. Avoid `launchctl enable` unless changing an
  explicit `true`; rollback only that mutation and re-query the complete map so
  exact restoration remains provable without an unsupported remove-override
  operation.

### 2026-07-19 — macOS shell compatibility needs runtime tests, not syntax checks alone

- Stock macOS `/bin/bash` is still Bash 3.2. A script can pass `bash -n` while
  failing at runtime on unsupported commands such as `mapfile`, or while
  expanding an explicitly empty array under `set -u`.
- Execute scheduler-facing shell workloads with `/bin/bash` against both an
  empty portfolio and a representative repository fixture. Keep indexed-array
  loops safe when discovery returns no repositories.
- Do not assume GNU utility behavior on macOS. Use portable syntax where
  possible and explicit platform branches for differences such as GNU
  `du --exclude` versus BSD `du -I`.

### 2026-06-29 — Check Android TV network placement before diagnosing ADB

- A Sharp Android TV 10 device with USB debugging enabled exposed authenticated
  ADB on TCP port 5555 only after it joined the primary Wi-Fi network. Guest
  isolation had made the port appear unavailable from the management host.
- Before concluding that an Android TV firmware lacks network ADB, verify both
  devices are on the intended non-isolated network, confirm the TV's current
  per-SSID MAC and lease, then retest the standard ADB port.
- On this firmware, ADB could revoke AirScreen location permission and deny
  overlay access while preserving AirPlay, but Android blocked shell-level
  disabling of the app's boot receiver. Keep boot/background startup as a
  manual in-app control.
- For `io.github.jqssun.airplay`, `AirPlayService` is deliberately
  `exported=false`, so shell `am startservice` and `am stopservice` are not a
  supported control API. A reliable ADB wrapper can keep launch-time auto-start
  enabled while boot start remains disabled: launch the package to start, use
  `am force-stop` to stop, and inspect `dumpsys` plus DNS-SD for status.

### 2026-06-28 — Do not use `path` as a loop variable in zsh

- In zsh, `path` is a special array tied to the `PATH` environment variable.
  Assigning a filesystem path to a loop variable named `path` can replace
  command lookup and make subsequent commands fail with `command not found`.
- Use names such as `target_path` in zsh verification and cleanup scripts.

### 2026-06-25 — Ephemeral ports are not a DoS boundary

- Moving a listening service to a randomized high port does not materially
  reduce denial-of-service risk once the service is discoverable or its ingress
  proxy remains on a stable port.
- Classify exposure by bind address, interface, firewall zone, and reverse
  proxy path before changing port numbers. Loopback-only backends behind Caddy
  gain no security from port rotation.
- Do not assume high ports are filtered. Audit active firewalld zones for broad
  ranges such as `1025-65535/tcp` and `1025-65535/udp`; those ranges make
  ephemeral listeners reachable on the associated interface.
- Prefer loopback or Unix sockets for proxy backends, VPN-interface binds for
  direct private services, narrow per-service firewall rules, and rate or
  connection limits at the stable ingress.
- When converting a broad firewalld range into explicit exceptions, do not use
  `--query-port` to decide whether the explicit rule exists: firewalld can
  report a port as allowed because a containing range covers it. Inspect
  `--list-ports` for the exact token, add the explicit exception first, then
  remove the broad range and reload.
- A WireGuard interface assigned to firewalld's `trusted` zone bypasses
  per-service allowlists because that zone uses `target=ACCEPT`. Move private
  VPN ingress to a default-target zone with explicit services and ports, and
  remove any duplicate VPN-subnet source assignment from `trusted` or the
  source rule will preserve the bypass after the interface moves.
- Keep the owning WireGuard installer aligned with the hardened zone. If a
  shared installer still defaults to `trusted`, invoke its explicit
  `--firewall-zone` override or update that default before future rebuilds;
  otherwise a routine reinstall can silently restore unrestricted VPN ingress.
- Before closing a broad port range, inventory listeners that relied on it
  implicitly. Peer-to-peer ingress such as Transmission's TCP/UDP peer port
  needs an explicit replacement rule even when its administrative RPC endpoint
  remains loopback-only.

### 2026-06-25 — External API clients need timeouts and bounded retries

- Every outbound network request should set a finite timeout; exception handling
  cannot recover from a request that never returns.
- Retry loops should have a maximum attempt count or elapsed-time budget and
  surface a clear failure after exhaustion instead of blocking unattended jobs
  forever.
- Add tests for persistent transport errors and repeated non-success responses,
  not only successful responses or one transient failure.

### 2026-06-22 — Template seed files should cover generated-output sensitivity and optional-dependency CI

- Repeated repo-level security policies treat generated exports, datasets,
  debug snapshots, and artifact bundles as sensitive until reviewed; new repo
  `SECURITY.md` seeds should say this explicitly instead of only naming live
  secrets.
- Repeated Python repo lessons show that optional dependency groups need CI to
  install the dev/test extra, such as `pip install -e ".[dev]"`, because bare
  editable installs can pass locally but fail in clean CI when optional backends
  are imported by tests.

### 2026-06-21 — Pre-commit all-files does not validate untracked generated artifacts

- `pre-commit run --all-files` only runs against tracked files. If a change adds
  new generated artifacts, validate them with `pre-commit run --files <paths>`
  before commit, or stage them first and rerun the full gate.
- Otherwise CI can fail on fresh checkout for basic hooks such as
  `end-of-file-fixer` even though local all-files validation appeared clean
  before the new files were tracked.

### 2026-06-21 — New systemd-managed repo scripts need an explicit executability check before install

- If a user service `ExecStart=` points straight at a repo script, confirm the
  script has the executable bit before treating the unit as ready.
- Otherwise systemd fails with `status=203/EXEC` and `Permission denied` even
  though the file path and shebang are correct.
- For traction-control installer work, add `bash -n` plus an `ls -l` or mode
  check for any newly introduced script, then run one live no-op start when the
  service is intended to be operator-triggered.

### 2026-06-18 — WebTerm launchers must agree on the base tmux session

Session launchers such as `session-control` and WebTerm must target the same
base tmux session. If a web launcher appears to open only blank shells, first
compare the launcher config (`SESSION_CONTROL_TMUX_SESSION`), the WebTerm local
config (`WEBTERM_TMUX_SESSION`), and the live `ttyd.service` /
`pit-box-api.service` `ExecStart` lines. A stale WebTerm unit can attach browser
tabs and API state to the old base session while the launcher correctly created
the intended resume window in the new one.

Keep `WEBTERM_TMUX_SESSION` explicit in the owning repo's local `settings.env`,
regenerate the ignored build units, and apply them with the repo's sudo rebuild
command instead of changing provider resume-command generation.

### 2026-06-18 — Claude CLI produces no stdout in `$()` subshell inside systemd user services

In a systemd user service session (no controlling terminal), the Claude CLI
exits 0 but writes nothing to stdout when its output is captured in a `$()`
subshell. The same invocation works in an interactive shell and via direct file
redirect (`> file`). This caused every scheduled agentic run to silently no-op.

**Fix:** Always write agent output directly to a file instead of capturing
with `OUTPUT="$(run_claude 2>&1)"`. Use:

```bash
run_claude > "${AGENT_OUTPUT_FILE}" 2>&1
AGENT_STATUS=$?
cat "${AGENT_OUTPUT_FILE}" >> "${LOG_FILE}"
```

This applies to all three providers (codex, claude, copilot) in any agentic
script that runs as a systemd oneshot service. The readiness probe using
`claude auth status` works fine (local operation, no API call). The broken
pattern will always show `agent exit status: 0` with an empty agent-output.txt
(1 byte, just a newline from `printf '%s\n' ""`).

### 2026-06-20 — Discovery-only maintenance modes must not depend on repair-provider readiness

- When a maintenance script supports a read-only discovery-only mode, skip any
  provider readiness probes that exist only to launch a later repair or
  authoring agent.
- Otherwise discovery can fail for unrelated model-auth, quota, or
  provider-session reasons even though the read-only GitHub/API inventory path
  is healthy.
- For split agentic designs, treat discovery auth and repair auth as separate
  contracts and keep the discovery half runnable on its own.

### 2026-06-20 — Provider-selection logs must not share stdout with command-substitution results

- If a helper like `agentic_resolve_provider` returns a provider name through
  stdout and is called inside `$(...)`, redirect any readiness or status logs
  to stderr first.
- Otherwise human-readable readiness logs contaminate the captured provider
  string and downstream logic sees a malformed provider value.
- This applies to shared provider-selection helpers used by unattended systemd
  jobs, where stdout is often both machine-consumed and journal-captured.

### 2026-06-18 — Do not run ad hoc `/tmp` scripts that mutate shared Caddy or dnsmasq state

Temporary scripts that append directly to `/etc/caddy/Caddyfile`,
`/etc/dnsmasq.d/*.conf`, or `/etc/hosts` bypass the portfolio service registry
and can break unrelated services. A crew-chief bench setup script did this by
adding a Caddy site and reloading Caddy without preserving
`import Caddyfile.d/*.caddy`, which made WebTerm return an empty `200` because
its repo-owned drop-in was ignored.

New internal web surfaces should be added through `wiring-harness` registry
entries or through the owning repo's checked-in install/rebuild scripts, with
the generated config reviewed before reload. For emergency recovery, prefer a
temporary Caddy admin API load that restores the missing import, then apply the
persistent fix through the owning repo's sudo rebuild command.

### 2026-06-18 — KeePass profile names, entry paths, and local machine paths must never appear in tracked example files or docs

The pattern `profile = infra` (or any real vault name: `personal`, `finance`, `master`, `work`) in tracked config/example files is a security incident. Similarly, hardcoded local machine paths (`/mnt/4tb-m2/git/`, device hostnames like `bully` in mount paths) and real KeePass entry paths must not appear in README, AGENTS.md, blueprint, LESSONSLEARNED, or example files.

**Correct conventions:**
- Example config files: `profile = your-profile`, `keepass_entry = your-service/component/purpose`
- Python source defaults: `DEFAULT_KEEPASS_PROFILE = ""` (empty string, require explicit config)
- Machine paths in docs or lessons: `$VARIABLE`, `<placeholder>`, or `relative/path`
- Snowbridge mount paths: `/mnt/snowbridge/receipts` not `/mnt/setup/<device>/...`
- Private application workspace: `$REPO_ROOT` or
  `$(git rev-parse --show-toplevel)`, never a tracked machine-specific path

**Enforcement:** The `keepass-real-profile-name` gitleaks rule (added 2026-06-18 across all portfolio repos) catches `profile = (infra|personal|finance|master)` in non-doc files. The `portfolio-git-workspace-path` rule catches absolute local paths. Both rules have baselines for historical commits that can't be rewritten. Run `gitleaks git --config .gitleaks.toml --baseline-path .gitleaks-baseline.json` before publishing any repo as public.

### 2026-06-18 — LESSONSLEARNED.md command examples must use env vars or placeholders for machine-specific paths

When a lesson includes a command invocation, never paste the literal local path. Use `$VARIABLE` or `<path-to-repo>` instead. Example: `python3 "$SHOCK_RELAY_ROOT/services/gmail-imap/send_email.py" <to> <subject> <body>` with a note that `SHOCK_RELAY_ROOT` is the local sibling path. This makes lessons portable and safe to leave in tracked public files.

### 2026-06-18 — Baseline generation: always use `gitleaks git -r /tmp/file.json && cp /tmp/file.json .gitleaks-baseline.json`

Writing `.gitleaks-baseline.json` manually produces fingerprint mismatches. Always generate it by running `gitleaks git --config .gitleaks.toml --no-banner -r /tmp/repo-baseline.json` (which exits 1 on leaks but still writes the file), then copy the output directly to `.gitleaks-baseline.json`. Verify clean with `gitleaks git --baseline-path .gitleaks-baseline.json`. Never hand-craft the JSON.

### 2026-06-17 — Never record literal secret values in durable lessons or command examples

Durable lessons may describe where a secret is stored, which entry or attribute
name to read, and which command pattern to use, but they must never include the
secret value itself. Use placeholders such as `<passphrase-from-keepass>` in
tracked docs, examples, commit messages, PR bodies, and handoff notes. If a
literal credential, token, private path, or private identifier lands in tracked
history, treat it as a secret incident: remove it from the current tree, rewrite
published history, force-push the sanitized refs, and rotate the affected
secret.

### 2026-06-17 — Reusable workflows in `casonk/.github`; git commit email must be the GitHub no-reply address

All portfolio CI workflow action version pins belong exclusively in `casonk/.github` (locally `./util-repos/dot-github`). Calling repos reference them as `uses: casonk/.github/.github/workflows/<name>.yml@main` — no action pins in the caller. A single Dependabot PR on `casonk/.github` propagates to all repos automatically. Because callers use `@main` (not a semver pin), Dependabot on individual repos generates no `github-actions` PRs — no conflict.

When committing to a newly-initialized repo that will be pushed to GitHub, set `user.email` to the GitHub no-reply address (`<userid>+<username>@users.noreply.github.com`) before the first commit. GitHub blocks pushes from private email addresses; configure the private email only in local git config, never in tracked files or commits on repos with push protection enabled.

### 2026-06-17 — Never install third-party packages without explicit user confirmation; prefer existing portfolio tooling

During a security triage session, `pykeepass` (a third-party library that opens `.kdbx` files directly) was installed via `pip install pykeepass --user` to write a SHA-256 hash as a custom KeePass attribute — without first asking the user. This violated two rules:

1. **Confirmation gate**: installing a new package is a trust decision (supply chain, scope, persistence). Always ask the user before running any `pip install`, `npm install`, `brew install`, `apt install`, or equivalent.
2. **Portfolio tooling preference**: the `auto-pass` shared utility (`./util-repos/auto-pass`) exposes `upsert_keepassxc_entry(entry, username, password)`, which uses `keepassxc-cli` to create or update a dedicated KeePass entry. A new entry with the hash stored as the password field is the correct, standard pattern — no third-party library needed.

**Correct pattern for storing a credential-derived value** (e.g., a Guacamole SHA-256 hash):
- Create a dedicated KeePass entry: e.g., `service-name/component/hash-entry`
- Store the hash as the `password` field via `upsert_keepassxc_entry`
- Read it back with `resolve_keepassxc_entry` and `attrs_map={"hash": "password"}`

**Why `keepassxc-cli` lacks `--custom-attribute` on `add`/`edit`** (as of v2.7.12): this was the root cause of the pykeepass detour. When a CLI doesn't support a needed flag, look for a creative fit within existing commands before installing a new library.

**How to apply**: Before any `pip install` (or equivalent), explicitly state what the package does and ask for confirmation. Prefer auto-pass, keepassxc-cli, or other existing portfolio tooling over new package installs for credential and KeePass operations.

### 2026-06-16 — Loading an SSH key passphrase non-interactively from KeePass; use `sshpass` + `ssh-add`

To load `~/.ssh/id_ed25519` non-interactively, retrieve the passphrase from the
relevant KeePass entry and pass it via `sshpass`:
```bash
eval "$(ssh-agent -s)"
sshpass -P "passphrase" -p "<passphrase-from-keepass>" ssh-add ~/.ssh/id_ed25519
```
Store the passphrase as a custom attribute in the relevant KeePass entry (the KeePassXC SSH
agent integration reads it from the Notes SSH section as `passphrase: <attribute-name>`).
The `SSH_ASKPASS` / `DISPLAY` trick does not work headlessly; `sshpass -P passphrase`
is the reliable path. Each Bash tool call runs in a fresh shell, so all steps
(agent start, key add, git push) must be chained with `&&` in a single command.

### 2026-06-14 — Wiring-harness Caddy regeneration can orphan repo-owned drop-ins

When `wiring-harness/scripts/setup_caddy.py --provision` rewrites
`/etc/caddy/Caddyfile`, it can remove the `import Caddyfile.d/*.caddy` line that
repo-owned Caddy sites such as `pit-box-webterm` depend on. The result is a
hostname that still resolves and still has a backend running, but Caddy serves
an empty default response because the repo-owned drop-in is ignored.

For any service with `ingress = "repo-caddy"`, verify both the drop-in file and
the main Caddyfile import are active after wiring-harness regeneration. If a
non-sudo emergency restore is needed, adapt a temporary Caddyfile that imports
`/etc/caddy/Caddyfile.d/*.caddy` and POST it to Caddy's localhost admin API,
then hand off `sudo ./scripts/rebuild_webservices.sh caddy` from the owning repo
for the persistent `/etc/caddy/Caddyfile` fix.

### 2026-06-13 — dnsmasq bind-interfaces and bind-dynamic are mutually exclusive across drop-in files

When multiple repos (short-circuit, pit-box) each install a dnsmasq drop-in config to
`/etc/dnsmasq.d/`, a `bind-interfaces` in one file and `bind-dynamic` in another causes
dnsmasq to fail silently at boot with "cannot set --bind-interfaces and --bind-dynamic".
The failure kills DNS resolution for all WireGuard peers, making all `.internal` web services
unreachable even though Caddy and backends are running fine.

Always use `bind-dynamic` for WireGuard-facing dnsmasq configs — it handles the interface
coming up after dnsmasq starts and is compatible with multi-interface setups. Run
`dnsmasq --test` after writing any new dnsmasq config to catch conflicts immediately.
Add a systemd `OnFailure=` drop-in to dnsmasq so boot-time failures trigger an email
rather than requiring manual triage.

### 2026-06-11 — Stale-file rotation must target ignored generated state, not tracked history

When reviewing old files for archive rotation, classify candidates by ownership
before age or size. Good automation targets are ignored generated outputs,
runtime caches, debug snapshots, temp downloads, reports, and browser profiles
with a verified restore path. Do not move tracked coursework, certifications,
source docs, credentials, raw private/account data, or irreplaceable inputs into
generic archive rotation just because they are old. Prefer repo-local reversible
tarball archives with manifests, retention limits, and restore commands; add
post-run hooks when stale cleanup should happen by age, and keep tachometer
disk-pressure automation for pressure-triggered remediation.

### 2026-06-11 — End each meaningful session with a lesson-capture gate

Do not rely on memory to decide whether a reusable lesson should be written.
Before final reporting, explicitly classify the session outcome: if the work
revealed a reusable rule, failure mode, workflow pattern, provider quirk,
verification condition, or safety boundary, update the appropriate
`LESSONSLEARNED.md`; otherwise say no durable lesson was added and why. This
prevents durable guidance from being buried only in `CHATHISTORY.md` or
conversation.

### 2026-06-09 — Never silently drop UI functionality when refactoring layout

When restructuring HTML layout (splitting rows, merging rows, changing toolbar structure), audit every button and link in the original against the new version before writing the file. Do not remove any interactive element without explicit user confirmation — even if it looks redundant (e.g., a `home` link that also exists in the topbar). Silently dropping functionality forces the user to catch regressions themselves and wastes round-trips.

### 2026-06-02 — GNOME auto-suspend can drop all services when UPower cannot detect a power supply

- On a desktop with no battery or UPS, UPower may report `battery-missing-symbolic` and `unknown` power state.
- When this happens, GNOME `gsd-power` defaults to the battery idle policy (`sleep-inactive-battery-type`), which was configured to `suspend` after 900 seconds (15 minutes) of session idle.
- The resulting `systemd-logind.Suspend()` call drops the ethernet link entirely (`enp5s0: Link is Down`), taking down Caddy, Samba, all Flask web services, and WireGuard tunnels.
- Symptom pattern: "services go offline ~30 minutes after boot" = ~15 min active use + ~15 min GNOME idle timer firing on battery policy.

**Two separate dconf databases must both be fixed:**

1. **User session (gsettings):** `gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type 'nothing'` and `sleep-inactive-battery-timeout 0`. Set both AC and battery variants. This persists via dconf and takes effect immediately for the logged-in user.
2. **GDM login screen (system dconf):** The GDM greeter runs as the `gdm` user with its own dconf database at `/etc/dconf/db/gdm.d/`. It does NOT read the desktop user's gsettings. Use `fedora-debugg/scripts/install_gdm_no_auto_suspend.sh` to install a locked GDM dconf policy, then run `sudo dconf update`. Requires a reboot or GDM restart to take effect.

Fixing only the user gsettings is insufficient — the machine will still suspend when the login screen is shown (e.g., after a fresh boot before login, or after screen lock).

**Do not use `systemd-inhibit --mode=block` from a system service:** polkit denies `org.freedesktop.login1.inhibit-block-sleep` to non-interactive system services even when running as root. The service loops with exit status 1 until systemd's restart rate-limit disables it. The dconf fix is the correct and sufficient solution.

### 2026-05-17 — Gitleaks Action v2 ignores unsupported `args` input

- `gitleaks/gitleaks-action@v2` does not declare an `args` input. GitHub Actions logs this as `Unexpected input(s) 'args'`, then runs the action's default event behavior.
- For scheduled full-history scans that need `.gitleaks-baseline.json`, run the Gitleaks CLI directly with `--baseline-path` instead of trying to pass CLI flags through the action.
- Keep push/PR scans on the action's event-aware defaults only when the workflow does not need custom CLI flags.
- CI-repair discovery must include scheduled workflow runs, not only `push` runs, because weekly full-history scans can fail after the latest push run has already passed.

### 2026-05-10 — Tachometer disk pressure should trigger reversible repo archive automation

- Treat open tachometer `system.disk` / `host.disk` backlog entries and summary disk utilization above threshold as automation triggers, not just dashboard warnings.
- The control-plane response is `scripts/tachometer_disk_pressure_agentic.sh`: inventory tachometer backlog/summary files, skip dirty repos by default, and only launch an agent for clean candidate repos.
- The agent should implement or repair reversible repo-local compression/decompression for local-only caches, generated artifacts, temporary downloads, and debug snapshots. Do not delete source data, credentials, raw private inputs, or irreplaceable user data as the default disk-pressure response.

### 2026-05-06 — Agents must hand off sudo commands to humans

- Agents in this portfolio cannot complete interactive `sudo` prompts. Treat any sudo-required step as a human handoff, not as an agent-executable action.
- When work requires elevated system changes, finish and validate the non-sudo repo changes first, then give the user the exact `sudo` command(s) to run and ask them to share the output.
- Do not repeatedly retry `sudo -n` after it reports that a password is required, and do not report a live sudo-backed deployment as complete until the user has run it.

### 2026-05-03 — .gitleaks-baseline.json must be excluded from the portfolio-git-workspace-path rule

- The `.gitleaks-baseline.json` file records known findings with their `Match` and `Secret` values verbatim, which include the local machine git workspace path.
- When the baseline file is committed and pushed, the push-triggered gitleaks CI scan finds those path values in the new file and fails.
- Fix: add `'''\.gitleaks-baseline\.json$'''` to the `[rules.allowlist]` paths for `portfolio-git-workspace-path` in `.gitleaks.toml`. The baseline is an internal gitleaks artifact; scanning it for violations is self-defeating.
- When deploying the secret-scan guardrails with `deploy-secret-scan.sh`, always confirm the baseline file is excluded from scanning before pushing.

### 2026-05-03 — CI repair agent must use claude, not codex

- The `ci-repair-agentic.service` used `CI_REPAIR_AGENTIC_PROVIDER=auto`, which selected codex first. Codex passed the readiness probe but produced no output and made no fixes (exit 0, empty output).
- Changed the service to `CI_REPAIR_AGENTIC_PROVIDER=claude` so the repair agent uses the Claude CLI, which reliably works for this cross-repo repair workflow.
- When reviewing the agent logs, check `~/.local/share/ci-repair-agentic/latest-output.txt` for empty output as a signal the wrong provider was selected.

### 2026-05-01 — gitleaks allowlist regex matches against the captured match text, not the full line

- When a gitleaks rule captures a short regex (e.g., `target\s*=\s*"\+1`), the global `[allowlist]` regexes are tested against that captured text, not the full file line.
- An allowlist entry like `\+1[Xx]{5,}` cannot suppress a rule whose regex only captures `+1` followed by a digit before the allowlist is even tested.
- Fix: make the detection regex itself specific enough that it never matches the known-safe pattern (e.g., change to full E.164 `\+1[2-9]\d{9}` so `+1XXXXXXXXXX` doesn't match in the first place).

### 2026-05-01 — `pre-commit run --files` crashes when called from a different repo's context

- Running `pre-commit run --files /path/to/other-repo/file` from inside repo A crashes `check-added-large-files` with a `git check-attr` non-zero exit (exit 128) because git tries to resolve the path relative to repo A, not the file's actual repo.
- Deploy scripts that call `pre-commit run --files <target-repo-file>` while cwd is the control-plane repo will always hit this error.
- The WARN+continue fallback in the deploy script is correct behavior here. If strict validation is needed, change to `git -C <target-repo> diff --cached | pre-commit run --stdin-filename ...` or just skip the pre-commit sanity check step entirely in cross-repo deploy scripts.

### 2026-05-01 — Tachometer [notify] fields contain PII and must never be tracked

- Every repo's `config/tachometer/profile.toml` had a `[notify]` section with a personal phone number (`target`) and a local filesystem path (`shock_relay_root`) committed in tracked history across 26 repos.
- These fields are machine-local personal contact info — treat them exactly like `REFS-LOCAL.md`: gitignore them or leave them empty in the tracked file.
- The safe tracked state: `shock_relay_root = ""` and `target = ""` with a comment directing contributors to set them via local config. Never seed these with real values in the shared template.
- Remediation required `git-filter-repo --replace-text` (for blobs) AND `git-filter-repo --replace-message` (for commit messages) applied separately — `--replace-text` does not touch commit message bodies. Run both together in a single invocation to avoid partial scrubs: `git-filter-repo --replace-text <file> --replace-message <file> --force`.
- For mirror/bare clones, filter-repo does not update `refs/heads/*` correctly (known limitation) — always do history rewrites on a regular (non-mirror, non-bare) clone, then force-push.

### 2026-04-29 — Fine-grained GitHub PATs need explicit repo grants and the correct auth username in git URLs

- Fine-grained PATs only cover the specific repos listed when the token was created; a token that excludes a private sibling repo will return 404 at `pip install` time even within the same account.
- When using a fine-grained PAT in a git URL, the username **must** be `x-access-token`, not `${{ github.actor }}`; classic PATs work with either.
- If a fine-grained PAT is later updated to cover "all repositories" (or to explicitly add the missing repos), switch CI secrets to it as the canonical agent token rather than keeping a classic PAT as a workaround.
- A fine-grained PAT (all repos, code read + workflows write) is the correct long-term token for portfolio CI secrets; a classic PAT with `repo` scope is the fallback. Store each token in a dedicated KeePass entry and reference it by name in CI secrets.

### 2026-04-29 — pylint matrix must not exceed windshield's Python floor

- If a pylint workflow matrix includes Python versions below `3.10` but the repo installs windshield as a dependency (which declares `requires-python = ">=3.10"`), pip will refuse the install on older interpreters.
- Either narrow the pylint matrix to only versions that meet the highest `requires-python` floor among all dependencies, or use `--ignore-requires-python` only when the version mismatch is intentional and understood.

### 2026-04-21 — Expand consent categories when AI/model or health-adjacent workflows become first-class

- A broad personal-tools consent statement is not precise enough once the portfolio grows into explicit model-mediated workflows or health-adjacent research datasets.
- Add category-level consent documents for those new domains in `./doc-repos/my-consent` and then tighten the neighboring financial, messaging, and secret wording to match the actual integrations.
- Keep the split category-based rather than repo-specific unless a provider or regulatory surface has its own materially different opt-in requirement.

### 2026-04-22 — Large portfolio CI sweeps must account for isolated checkouts and minimum Python versions

- A local workspace with sibling utility repos can hide CI failures when tests accidentally rely on those siblings existing next to the repo under test; browser/credential fallback tests should stub shared-repo lookups instead of depending on `./util-repos/*` being present in GitHub Actions.
- When a repo still lints or tests against Python `3.10` or `3.11`, avoid writing syntax that only parses on newer local interpreters such as Python `3.12+`; nested f-string quote reuse can pass locally and still fail hosted lint.
- During post-push CI repair, compare hosted failures against local environment assumptions first before assuming the underlying feature logic is broken.

### 2026-04-19 — Scheduled bug sweeps should stay review-first and target clean code repos

- A daily portfolio-wide bug-scan should inventory candidate repos from tracked source files first, so documentation-only repos are not treated as code-review targets by accident.
- Default unattended bug hunting to review-only output and logs; a generic daily sweep should not silently rewrite code unless a fix is extremely small, high-confidence, and locally verifiable.
- Skip dirty worktrees by default during bug sweeps so potential findings are not mixed with in-progress local edits.

### 2026-04-19 — Scheduled CI repair should inventory current failures before launching an agent

- An unattended CI-fix job should first identify which repos actually have a failing latest default-branch push run; otherwise the agent wastes time sweeping healthy repos and may broaden scope without evidence.
- Skip dirty worktrees by default during scheduled CI repair so the automation does not mix emergency CI remediation with in-progress local edits.
- When one repo carries multiple unattended agentic jobs, stagger their boot delays so they do not routinely start at the same moment after login or downtime recovery.

### 2026-04-19 — Scheduled agentic maintenance should preflight dirty target files and use an explicit provider order

- Unattended cross-repo agent runs should skip when the tracked files they are meant to review are already dirty; otherwise an automatic doc-consolidation pass can trample in-progress manual edits.
- When several agent CLIs are available, scheduled automation should use an explicit preference order and a fixed non-interactive mode instead of assuming an interactive operator will choose at runtime.
- When the selected model matters, do a cheap CLI readiness probe for that exact provider/model pair before launching the full maintenance prompt so quota or overload problems are discovered during provider selection instead of halfway through the real job.
- Keep unattended agent credentials and local profile overrides in local-only `EnvironmentFile` paths rather than tracked manifests; tracked defaults should carry provider/model choice, not live secrets.

### 2026-04-19 — Promote repeated example-scrubbing and admin-surface guidance into shared templates

- When several repos independently add the same warning about public `.example` files, synthetic placeholders, or local-only `CHATHISTORY.md`, move that language into the shared `SECURITY.md` and `LESSONSLEARNED.md` templates instead of leaving it scattered across repo-local files.
- Shared templates should also carry the conditional baseline that local dashboards/admin surfaces default to loopback and that wider exposure is an explicit trust-boundary decision, not just a README assumption.

### 2026-04-19 — Document intentional trust-boundary assumptions and break-glass TLS bypasses explicitly

- Generic `SECURITY.md` text is not enough when a repo intentionally listens on a LAN interface or exposes an insecure TLS override for troubleshooting.
- If a service is meant for a trusted LAN/VPN only, say that directly in `SECURITY.md` and point at the concrete bind setting that widens exposure.
- If a repo exposes `verify_tls: false` or `*.tls.insecure_skip_verify`, document those flags as short-lived break-glass settings and tell operators to prefer CA configuration over disabling verification.

### 2026-04-19 — Admin UIs and dashboards must default to loopback unless auth is built in

- If a repo expects Caddy, mTLS, or WireGuard to provide the trust boundary, keep the app's standalone default on `127.0.0.1` rather than `0.0.0.0`.
- Do not rely on deployment docs alone to protect state-changing POST routes; either require auth/CSRF in the app or make wider network exposure an explicit opt-in.
- During portfolio security audits, compare code bind defaults against example manifests and README deployment guidance to catch drift between the documented boundary and the actual runtime default.

### 2026-04-19 — Seed new repo SECURITY.md files from a shared template, then specialize

- A concept-based linter catches missing policy coverage, but it does not prevent copy/paste drift by itself.
- New repos should start from a shared `SECURITY.md` template that already covers private reporting, public-disclosure avoidance, and sensitive-content examples.
- After seeding from the template, add repo-specific boundaries such as localhost-only admin UIs, private datasets, wallet data, or infrastructure topology in the same scaffold step.

### 2026-04-11 — SECURITY.md policy lint should be concept-based and extend the existing scheduled audit

- Portfolio `SECURITY.md` files already vary by repo, so content lint should check for concepts like private reporting, public-disclosure avoidance, and sensitive-content guidance instead of enforcing one exact heading template.
- The right integration point is the existing `traction-control` scheduled governance audit, not a separate repo, when the scope is portfolio-local documentation policy enforcement.
- Repo-name copy/paste mistakes inside security-reporting text are common enough to check automatically and cheap enough to include in the daily audit.

### 2026-04-11 — Centralize repeated personal-data consent by category in `my-consent`

- When several sibling repos process the same kind of personal data, prefer one category-level consent statement in `./doc-repos/my-consent` instead of cloning near-identical repo-specific wording.
- Add repo-local links back to the matching consent document from the affected repos so the consent is discoverable where the processing happens.
- Reserve repo-unique consent files for materially different surfaces, such as provider-specific opt-in requirements or a distinctly different data category.

### 2026-04-09 — Stage a brand-new repo before trusting `pre-commit run --all-files`

- In a freshly initialized repository, `pre-commit run --all-files` only scans tracked files, so a fully untracked scaffold can misleadingly report that every hook was skipped.
- After creating a new repo baseline, stage the tracked files before treating the pre-commit result as a real validation signal.
- Keep intentionally local files such as `CHATHISTORY.md` and `REFS-LOCAL.md` gitignored while staging the tracked baseline for verification.

### 2026-04-07 — Always append exactly one final newline when inserting content at the end of a file

- The `end-of-file-fixer` pre-commit hook requires every tracked file to end with exactly one `\n`.
- Scripted file appends that call `rstrip()` before writing can leave double trailing newlines (`\n\n`) if the written block itself ends with a blank line.
- Before committing any scripted file edit, verify with `od -c <file> | tail -2` that the file ends with exactly `.\n` and not `.\n\n`.
- In Python: `content.rstrip(b'\n\r\t ') + b'\n'` is the safe normalization pattern.

### 2026-04-07 — Pin ruff and black versions consistently between local dev, pre-commit, and CI

- Different ruff versions can disagree on import sort order (I001) and formatting choices, causing local-clean code to fail CI.
- When the portfolio standardizes on a new ruff or black version, update the CI `pip install ruff==X.Y.Z black==X.Y.Z` pins and the `.pre-commit-config.yaml` `rev: vX.Y.Z` entries in the same change.
- Always validate locally with the same ruff version that CI uses: `pip install ruff==0.15.9` before running `ruff check .` and `ruff format --check .` before any push.
- After any bulk pre-commit rev bump, scan all repo CI workflows for hard-pinned formatter versions and update them in the same change. Repos that install formatters only via pre-commit are safe; only repos with explicit `pip install ruff` steps need the pin update.

### 2026-04-07 — Run pre-commit locally before every push; repo AGENTS.md specifies exact commands

- Every repo's `AGENTS.md` now contains a "Local CI Verification" section with the exact commands to run before pushing.
- The portfolio-wide rule (traction-control AGENTS.md rule 9) is non-negotiable: do not push code that has not passed local verification.
- For Python repos: `pre-commit run --all-files` then `pytest -q`.
- For docs/ops repos: `pre-commit run --all-files` is the full gate.

### 2026-04-06 — Every repo carries REFS-PUBLIC.md (tracked) and REFS-LOCAL.md (gitignored)

- `REFS-PUBLIC.md` is tracked and documents external public repositories, datasets, APIs, and documentation that the repo depends on or references. Keep it free of private or machine-specific detail.
- `REFS-LOCAL.md` is gitignored and holds hard-coded local filesystem paths to reference files, sibling repos, or local data sources needed to operate the repo on this machine.
- Both files are seeded from `./util-repos/traction-control/docs/templates/` and must be present in every repo from day one.
- When adding or updating a dependency (public or local), update the appropriate file in the same change so references stay in sync with the code.

### 2026-04-04 — Shared scheduler abstractions belong in `./util-repos/clockwork`

- When repo-local cron snippets or `systemd` unit-generation logic start to repeat across the portfolio, move the scheduler description/rendering into `./util-repos/clockwork` instead of cloning another shell installer.
- Keep workload wrappers, notifications, and env bootstrap in the downstream repo; `clockwork` should own the declarative manifest, rendered scheduler artifacts, and install guidance.
- New scheduling workflows should update `clockwork` examples or downstream inventories in the same change so the shared abstraction stays grounded in real portfolio use.

### 2026-04-03 — Shared utility repos should track downstream usage in config/downstream-repos.toml

- Each shared utility repo should keep a tracked `config/downstream-repos.toml` inventory of known downstream repositories.
- Record repo paths relative to the portfolio root and keep the list focused on explicit code, config, or operational integrations rather than generic `AGENTS.md` cross-references.
- Update the inventory in the same change that adds or removes a cross-repo dependency so the control plane and the utility repo stay aligned.

### 2026-04-03 — dyno-lab is optional when a repo still tests older Python versions

- `./util-repos/dyno-lab` currently declares `requires-python = ">=3.10"`.
- Repos that still run GitHub Actions on older interpreters such as Python `3.8` or `3.9` must not unconditionally import `dyno_lab.fixtures` in `conftest.py`.
- For those repos, either gate the pytest plugin load on `find_spec("dyno_lab")` or install/use `dyno-lab` only in the newer matrix lanes that support it.

### 2026-04-03 — Ignore local `.codex` artifacts in repo roots

- A repo-root `.codex` path can appear as a local agent artifact and should not be committed.
- Add `.codex` to repo `.gitignore` files when it shows up, alongside other local-only handoff or tooling artifacts such as `CHATHISTORY.md`.
- Treat `.codex` as local workspace state unless a repository explicitly documents it as committed project content.

### 2026-03-26 — GitHub CLI access is unreliable inside the sandbox

- `gh` commands that need GitHub API access may fail inside the sandbox even when local login appears to succeed.
- Verify actual API access before relying on `gh auth` output alone.
- Expect `gh repo create`, `gh repo view`, and similar networked commands to need escalated execution in this environment.
- Prefer SSH remotes for `git push` when an SSH key is already available.

### 2026-03-26 — Avoid committing absolute local filesystem paths

- Do not commit local absolute paths when relative paths or location-neutral wording communicate the same workflow.
- Prefer references like `./util-repos/traction-control`, `../..`, or "portfolio root" over machine-specific mount points.
- Treat committed local path disclosure as a documentation hygiene and security issue, not just a style preference.

### 2026-03-26 — Inventory CI by workflow presence, not only by `ci.yml`

- Some repositories satisfy the CI standard through differently named workflows such as `black-pylint-pytest.yml` or publish-specific pipelines paired with test workflows.
- When auditing CI coverage, inspect `.github/workflows/` broadly before concluding that a repository has no CI.
- Prefer reporting "no workflow files found" over "missing `ci.yml`" unless the exact filename is itself the requirement being audited.

### 2026-03-26 — Bulk portfolio pushes should fetch first and expect repo-specific doc conflicts

- Before pushing a portfolio-wide batch, fetch each modified repo first so you know which branches are behind origin.
- Generic governance commits can conflict with repo-specific `CONTRIBUTING.md` files that were added upstream after the local branch last fetched.
- When those add/add conflicts happen, preserve the repo-specific workflow guidance and fold in only the useful generic contributor hygiene instead of replacing the file wholesale.

### 2026-03-26 — Portfolio publish work is not done until post-push workflows are checked

- After pushing changes that trigger GitHub Actions, review the resulting workflow runs instead of assuming the local validation was sufficient.
- Treat new CI failures as part of the same rollout and resolve them before calling the cross-repo change complete.

### 2026-03-26 — Repo-level AGENTS files should point back to the control plane

- Include a short control-plane reference in each repo-level `AGENTS.md` so an agent working inside any individual repo can still find the portfolio-wide standards.
- Use portfolio-root relative paths such as `./util-repos/traction-control` when describing where the shared standards live.

### 2026-03-26 — Shared utility repos should be advertised from every repo AGENTS file

- Keep the portfolio-standard utility repos discoverable from any repo-level `AGENTS.md`, especially `./util-repos/auto-pass`, `./util-repos/nordility`, `./util-repos/shock-relay`, and `./util-repos/snowbridge`.
- When a repo needs password management, VPN switching, external messaging, or SMB-based file sharing, steer agents toward those shared repos before they build a bespoke implementation.

### 2026-04-01 — New shared utility repos need control-plane and repo-AGENTS updates together

- When introducing a new portfolio utility repo, add it to the `traction-control` inventory and shared-utility documentation in the same change that creates the repo.
- Update the shared-utility snippet in repo-level `AGENTS.md` files at the same time so agents working inside other repos can discover the new implementation home immediately.

### 2026-04-01 — dyno-lab is the portfolio standard for shared test utilities

- Any repo that needs subprocess mocking, env patching, filesystem fixtures, CLI capture, HTTP session mocking, schema validation, smoke scaffolding, or shared pytest markers should depend on `./util-repos/dyno-lab` instead of re-implementing the pattern locally.
- Install via `pip install -e ./util-repos/dyno-lab` or as a local path dependency in `pyproject.toml`.
- Activate pytest fixtures with `pytest_plugins = ["dyno_lab.fixtures"]` in `conftest.py`.
- Register shared markers with `from dyno_lab.markers import register_markers` in `pytest_configure`.

### 2026-03-26 — Shared architecture toolchains should live in archility, not feature repos

- Keep PlantUML/draw.io bootstrap scripts, binary wrappers, and cross-repo architecture render entry points in `./util-repos/archility`.
- Feature repos should keep their diagram sources, renders, and contributor docs, but they should not become the long-term owners of shared architecture-tooling downloads.

### 2026-03-26 — Cross-repo architecture automation works best with fixed starter paths

- Keep the starter architecture surface consistent across repos with `docs/contributor-architecture-blueprint.md`, `docs/diagrams/repo-architecture.puml`, and `docs/diagrams/repo-architecture.drawio`.
- Use `./util-repos/archility` to generate or refresh that baseline instead of inventing repo-specific filenames for the same purpose.

### 2026-03-26 — Architecture render validation should check exact artifact paths, not only file counts

- PlantUML and Draw.io can emit different default filenames than the portfolio convention unless `archility` normalizes them explicitly.
- After changing shared architecture render orchestration, verify the exact expected artifacts such as `repo-architecture.puml.svg` and `repo-architecture.drawio.svg`, not only aggregate diagram counts.

### 2026-03-27 — Architecture docs must center on the primary execution or data flow, not folder structure

- For any repo type, architecture documentation should show how data or control flows through the system — ingestion, transformation, output, and confirmation paths — not just a listing of top-level directories or module names.
- Common failure mode: a diagram that names `src/`, `tests/`, and `scripts/` without showing how they connect or what the system actually does at runtime. Add type-specific context: what enters the system, what the primary computation or curation is, and what artifacts or side-effects leave it.
- Detailed per-repo-type authoring guidance (data-ingest lifecycle, simulation-evaluation loop, secret-wrapper subprocess branches, governance loop, etc.) lives in `./util-repos/archility/LESSONSLEARNED.md` and in the `archility` blueprint templates. Use `archility generate` to produce a deterministic starter, then deepen with an agent-authored pass that reads the actual code and data flow.
- Keep both paths on the same standard layout under `docs/` (`contributor-architecture-blueprint.md`, `docs/diagrams/repo-architecture.puml`, `docs/diagrams/repo-architecture.drawio`) so shared render and audit orchestration still works across the portfolio.

### 2026-03-28 — New repos should start with seeded durable lessons, not an empty placeholder

- Initialize repo-root `LESSONSLEARNED.md` from a shared control-plane template instead of leaving only "No durable lessons recorded yet."
- Keep that template limited to universal operating guidance: document the real workflow, keep local or private boundaries explicit, and re-run repo-appropriate validation after CI-facing changes.
- When the shared baseline changes, backfill those lessons into existing repos unless a repo-specific entry already captures the same rule more precisely.

### 2026-03-30 — Normalize SVG EOF in archility, not repo by repo

- Missing terminal newlines in generated `.svg` artifacts recur across downstream repos because the renderer is the shared source of truth for those files.
- Fix that class of failure in `./util-repos/archility` by normalizing final SVG outputs during the shared render handoff instead of chasing `end-of-file-fixer` failures repo by repo after pushes.

### 2026-04-01 — SSH key transfer to mobile devices should use snowbridge, not email or cloud

- When bootstrapping SSH access from a mobile device, copy the private key to the snowbridge SMB share so the phone can retrieve it via Files app over the LAN.
- Delete the key from the share immediately after the device imports it — the share is a transit medium, not a key store.
- The `authorized_keys` entry remains on the server; only the private key moves transiently through the share.
- This pattern avoids email, iCloud, or third-party cloud exposure of the private key while keeping the workflow simple.

### 2026-04-01 — WireGuard tooling should live in its own utility repo, not inside the service it protects

- When a setup tool (like WireGuard installation) is embedded inside a specific service repo (like snowbridge), it becomes invisible to other repos that could use the same tool.
- Extract standalone installer/configuration tools into their own dedicated utility repos so they can be used across multiple service repos without duplication.
- Keep the host-specific config templates (example and local files) in the service repo where they are semantically owned; move only the generic installer and tooling to the utility repo.
- Document the split clearly in both repos: the service repo keeps its configs and references the utility repo for the tooling.

### 2026-04-01 — Architecture diagram authoring rules (PlantUML and draw.io)

- **PlantUML**: avoid reserved activity-diagram keywords (`init`, `end`, `start`, `stop`, `fork`, `join`, `kill`) as element aliases — they silently switch the interpreter to activity mode and break `rectangle` + `-->` arrow syntax. Use names like `publicapi` or `pkg_init` instead.
- **PlantUML**: prefer `!pragma layout elk` over `smetana` for component/package diagrams with cross-package arrows. `elk` is bundled and handles cross-boundary `rectangle` links reliably; `smetana` fails on those cases.
- **draw.io**: always add `overflow=hidden` to cell styles (leaf cells and swimlane containers) and size with adequate height — at font size 12, allow at least 22 px per line plus 16 px padding (3-line box ≥ 82 px). Never commit diagrams with "Focus Root" placeholder labels.
- Prefer plain identifier text in draw.io box labels over Markdown backticks; backticked text formats oddly in direct PNG exports even when SVG looks fine.

### 2026-04-02 — Portfolio-wide test audit and dyno-lab integration

- Flat-module repos (no src/ layout) need `pythonpath = ["."]` in
  `[tool.pytest.ini_options]` so `pytest` resolves local imports without
  requiring `PYTHONPATH=.` to be set manually.
- A root `conftest.py` that calls `sys.path.insert(0, str(Path(__file__).parent))`
  achieves the same for repos where adding a full `pyproject.toml` is heavy.
- Test files named `*_validator.py` are NOT collected by pytest's default
  naming convention — always use `test_*.py` or `*_test.py`.
- dyno-lab can be referenced as a CI dev dep via:
  `pip install git+https://github.com/casonk/dyno-lab.git`
  until it is published to PyPI.

### 2026-04-03 — Always run ruff format after ruff --fix

- `ruff check --fix` fixes lint violations (F401, I001, etc.) but does NOT apply the
  black-style formatter.
- Always follow with `ruff format <files>` (or `ruff format .`) before committing,
  otherwise `ruff format --check` in CI will fail on a separate step.
- Quickest pattern: `ruff check --fix . && ruff format .`

### 2026-04-04 — Portfolio-wide Python formatter and linter canonical config

- Standard `pyproject.toml` config for every Python repo: `[tool.ruff]` with `line-length = 100`; `[tool.ruff.format]` with `quote-style = "double"` and `indent-style = "space"` (note: `line-length` is rejected by ruff in `[tool.ruff.format]` — it must live in the parent `[tool.ruff]` table); `[tool.black]` with `line-length = 100` and repo-appropriate `target-version`.
- Standard `[tool.ruff.lint]`: `select = ["E","F","I","UP","B","SIM"]`, `ignore = ["E501","B008","SIM108"]`. Add `SIM117` to `ignore` for test-heavy repos — nested `with` blocks in tests are often intentionally separate for readability. `ruff` target-version is a string (`"py310"`); `black` target-version is a list (`["py310"]`).
- Pre-commit ordering: `ruff-format` (preferred) BEFORE `black` (deprecated). CI ordering mirrors this: `ruff format --check .` (primary enforcing step) BEFORE `black --check --diff .` (deprecated, non-fatal when genuine incompatibility exists).
- Workflow: `ruff check --fix --unsafe-fixes . && ruff format . && black .` in that order. For repos without `pyproject.toml`, add `--line-length 100` flags to all ruff and black CLI commands.
- When both formatters coexist and genuinely disagree (multiline `if`-condition wrapping, magic trailing comma), use `# fmt: skip` on the offending line or extract the construct to a named variable — both formatters then agree or skip.
- Before running any formatter on a repo, check its CI step to confirm which formatter it enforces; the repo's `AGENTS.md` "Local CI Verification" section has the exact commands.

### 2026-04-03 — Inline `||` with quoted colon in GitHub Actions `run:` breaks YAML

- A one-line `run: command || echo "message: with colon"` is invalid YAML — the `:` inside
  the double-quoted string causes a YAML mapping-values-not-allowed parse error.
- The workflow fails with 0 jobs (nothing runs) and no diagnostic message.
- Fix: always use `run: |` block scalar when the command contains `||`, `&&`, or any string
  with a `:` that might be mistaken for a YAML key.
- Validate locally with `python3 -c "import yaml; yaml.safe_load(open(f).read())"` before pushing.

### 2026-04-04 — Use a clean worktree for CI repairs when the main checkout is dirty

- If a pushed branch exposes formatter or CI failures but the local checkout already has unrelated
  in-flight edits, create a clean detached worktree from the pushed head and fix the branch there.
- This keeps unrelated local work out of the repair commit and avoids having to stash or reset a
  dirty repo just to clear hosted CI.
- After the repair commit is pushed and hosted checks are green, remove the temporary worktree and
  leave the original checkout state unchanged.

### 2026-04-04 — Standardize repo-local profiling around tachometer

- The portfolio baseline for local profiling is now:
  `config/tachometer/profile.toml`, `scripts/run_tachometer_profile.sh`, and a
  `.gitignore` entry for `.tachometer/`.
- Keep profiling outputs local-only under `.tachometer/`; commit the manifest
  and wrapper, not the generated host-specific profile or summary JSON.
- When a repo needs repo-level or command-level profiling, prefer integrating
  with `./util-repos/tachometer` instead of adding another local profiler or
  ad hoc resource snapshot script.

### 2026-04-04 — Cross-repo tests must not depend on workstation layout or local env files

- If a test imports helpers from a sibling repo, make the import deterministic in
  CI and temporary worktrees: either clear stale modules before importing from the
  explicit sibling `src/` path or inject the needed dependency through `PYTHONPATH`
  during verification.
- If behavior depends on a local config file such as `auto-pass.env.local`, create
  a temporary fixture file in the test instead of assuming the developer machine
  already has one.
- Run at least one clean-environment verification pass before pushing repo-wide
  rollouts so path-coupled or host-coupled tests fail locally instead of only in
  hosted CI.

### 2026-04-11 — Restart active user timers after changing installed systemd calendar units

- Re-rendering a timer unit into `~/.config/systemd/user` and running
  `systemctl --user daemon-reload` plus `enable --now` is not enough when the
  timer is already active; the old schedule can remain in memory.
- After changing `OnCalendar`, explicitly run `systemctl --user restart
  <timer>.timer`, then verify both `systemctl --user status` and
  `systemctl --user list-timers --all` so the next trigger matches the new
  calendar expression.

### 2026-04-12 — Audit REFS drift by scanning both tracked and gitignored files

- `REFS-PUBLIC.md` drift is easy to miss because the starter template still looks structurally valid; scan for the placeholder domains and comments (`example.com`, `docs.example.com`, `github.com/org/repo`) instead of only checking file presence.
- `REFS-LOCAL.md` drift hides even more easily because those files are gitignored; a portfolio cleanup should scan and refresh both tracked `REFS-PUBLIC.md` and local-only `REFS-LOCAL.md`, not just the tracked side.
- For repos with no durable external upstreams, replacing the starter comments with a repo-specific "no standing public refs required" statement is better than leaving the generic template in place.

### 2026-04-12 — Publish dirty cross-repo rollouts from clean sibling worktrees and align formatter pins across local and hosted CI

- When many portfolio repos have unrelated local WIP, publish cross-repo documentation rollouts from clean sibling worktrees such as `<repo>.codex-publish`; that keeps commits scoped to the intended changes and prevents bundling unrelated edits from the main checkout.
- A full-repo `pre-commit run --all-files` in those clean worktrees will surface baseline drift that the dirty checkout may be hiding, including whitespace debt, invalid example YAML, brittle tests tied to a checkout directory name, and repo-local import assumptions. Treat those as real blockers and fix them in the clean worktree instead of weakening verification.
- If hosted CI installs formatter packages directly, pin the workflow formatter versions and arguments to match `.pre-commit-config.yaml` exactly. Otherwise a repo can pass local `pre-commit` but fail GitHub Actions on the same commit because the workflow pulled a newer or differently configured formatter.

### 2026-04-19 — SVG files generated by archility must end with a trailing newline

- PlantUML-generated `.svg` and `.puml.svg` artifacts sometimes omit the final newline, causing the `end-of-file-fixer` pre-commit hook to fail in CI.
- After rendering new diagram artifacts, run `pre-commit run end-of-file-fixer --all-files` before committing to catch this class of failure before push.
- The fix is in `archility`'s SVG normalization path — each new render pass should ensure final-newline compliance so downstream repos don't accumulate this failure.

### 2026-04-19 — Clean-worktree publish sweeps leave all main checkouts stale but that is expected

- After a portfolio-wide sweep that publishes from clean sibling worktrees, every main checkout will still show `behind=N` and local dirty tracked files that match what is already on origin/main.
- This is expected and not a blocker: the remote is correctly updated. The local dirty state is just the working tree having content that matches origin/main while the local `HEAD` pointer still points to the pre-sweep commit.
- Do not mistake "git status shows dirty" for "changes not yet published" — always compare against `git diff origin/main` to see what is genuinely unpublished.

### 2026-04-20 — For current private site inventories, trust local service registries over README examples

- For "what websites are live right now?" requests, use the local source of truth such as `wiring-harness/services.local.toml`, generated Caddyfiles, repo-local `settings.env`, and live listeners instead of relying on README example hostnames.
- Private infra READMEs can legitimately lag the local machine state; when they disagree, report the live configured hostname and explicitly call out the stale example so it does not propagate further.

### 2026-04-21 — If private hostnames are shared across repos, centralize them in one registry and have sibling repos consume it

- Once multiple repos refer to the same private browser/admin surfaces, a docs-only inventory is not enough; one repo should own the canonical hostname registry and sibling repos should resolve from it instead of keeping parallel hostname lists.
- For this portfolio, `wiring-harness/services.toml` plus `services.local.toml` is the right ownership point because it already governs shared Caddy, private DNS, and mTLS issuance.

### 2026-04-21 — Headless sessions cannot be assumed to have clipboard support

- Terminal-side clipboard tools like `wl-copy` may be installed but still unusable in headless sessions when `XDG_RUNTIME_DIR` / `WAYLAND_DISPLAY` are unset.
- When the user needs copyable commands from a headless session, prefer email or a local file fallback instead of assuming clipboard repair is possible from the terminal.

### 2026-04-21 — Triage failing clockwork jobs by separating scheduler defects from underlying workload failures

- A failed user timer/service is not automatically a `clockwork` bug. Check `systemctl --user status` and `journalctl --user-unit` first to see whether the failure is at the unit layer (`203/EXEC`, missing env, bad working directory) or inside the wrapped workload.
- For wrapper-style jobs, follow the nested `Run metadata:` and `Run log:` paths before changing scheduler manifests. Many failures are real downstream alerts such as expired tokens, checksum drift, MFA/TTY requirements, or repo-audit findings.
- Fix unit-layer defects in the shared scheduler/manifests; leave genuine workload failures as repo-specific alerts unless the user asked to repair the downstream pipeline too.

### 2026-04-21 — Timestamped current-state snapshots should not be verified against statement checksum manifests by default

- `verify-runs` against a local statement checksum manifest is appropriate for manifest-stable statement files, not for timestamped API snapshot outputs whose filenames change every run.
- If a scheduled job captures current-state JSON snapshots like `...-20260421T163038Z.json`, default that scheduler path to `--skip-checksum-verify` or equivalent and make checksum verification an explicit opt-in.
- Otherwise the job will fail with `target_not_in_manifest`, which looks like a scheduler failure but is really a mismatched verification policy.

### 2026-04-21 — Portfolio baseline docs and the daily audit must evolve together

- If `AGENTS.md` says a file is part of the standard repo baseline, the portfolio audit must check for it explicitly. Otherwise the written standard can drift far ahead of reality without any scheduled job flagging it.
- When adding a new baseline file like `BACKLOG.md`, update both the template set and `scripts/portfolio-audit.sh` in the same change.
- Exclude vendored third-party git repos from baseline enforcement unless you intentionally want to fork and normalize them.

### 2026-04-21 — Use shock-relay as the email fallback when Gmail MCP tools are unavailable

- Gmail MCP tools can disconnect mid-session; when that happens, send email via shock-relay instead of blocking or abandoning the task.
- Command: `python3 SHOCK_RELAY_ROOT_PLACEHOLDER/services/gmail-imap/send_email.py <to> <subject> <body>`
- The config is at `./util-repos/shock-relay/services/gmail-imap/config.local.yaml` and is already provisioned — no setup required.

### 2026-04-22 — Sibling-repo shims and test helpers must resolve through the git common dir to stay worktree-safe

- Clean publish worktrees under `/tmp` break any repo code or tests that assume a sibling utility repo lives next to the checked-out worktree path.
- When a repo needs a sibling like `dyno-lab` or `tachometer`, first try the normal local path search, then fall back to `git rev-parse --git-common-dir` and search upward from the real shared repo path behind the worktree.
- This keeps `pytest -q` and local compatibility shims valid in clean worktrees without forcing editable installs or special-case `PYTHONPATH` setup during cross-repo publish sweeps.

### 2026-05-08 — Caddy TLS cert changes require a full service restart, not a reload

- `systemctl --user reload caddy` does not re-read certificate files when cert content changes (e.g. after renewal or replacement). Only a full restart picks up the new certs.
- After updating or renewing a Caddy-managed TLS certificate, run `systemctl --user restart caddy` and confirm the new cert expiry in the browser or with `openssl s_client`.
- Applies to the shared Caddy instance managed by `./util-repos/wiring-harness`; any repo adding a Caddyfile.d drop-in should note this in its own deployment docs.

### 2026-05-08 — All new internal services must integrate via Caddyfile.d drop-in, not a competing proxy

- This machine runs a single shared Caddy instance managed by `./util-repos/wiring-harness` as the portfolio reverse proxy. All new internal web services must be wired in via a `Caddyfile.d/` drop-in rather than installing nginx, another Caddy instance, or any competing HTTP server on the same ports.
- Before adding any web-facing service, confirm what is already on 80/443: `ss -tlnp | grep ':80\|:443'` and `systemctl list-units --type=service --state=running | grep -iE 'http|web|caddy|apache'`.
- A conflicting port 80/443 bind will prevent the shared Caddy from starting after a reboot; competing proxy installs cause silent routing failures.

### 2026-05-08 — systemd service units require the execute bit on wrapped shell scripts

- A systemd service that calls a shell script via `ExecStart=` fails silently with `203/EXEC` if the script does not have the execute bit set.
- After creating or updating a service's wrapper script, run `chmod +x <script>` and then `systemctl --user daemon-reload` + `systemctl --user restart <service>` to confirm the unit starts cleanly.
- When shipping a new systemd service in a repo, include `chmod +x` in the install docs or Makefile target so the failure does not occur during setup.

### 2026-05-08 — systemctl user commands need the user's D-Bus environment

- `systemctl --user status`, `is-active`, `list-units`, and `list-timers` can run as the service owner without elevated privileges, but they still need access to the user's D-Bus session.
- `systemctl --user restart`, `stop`, `start`, `daemon-reload`, and `enable` mutate unit state and also need the same user-bus context; they fail from agent subprocesses when `$DBUS_SESSION_BUS_ADDRESS` / `$XDG_RUNTIME_DIR` are unset.
- In this Codex environment, if `/run/user/1000/bus` exists, use `XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus systemctl --user <command>` and run it outside the sandbox when required.
- `systemctl --machine=user@.host --user ...` may be suggested by the error text but can still fail with machine-transport permission errors; prefer the explicit user-bus environment first.
- In automation scripts that read then conditionally act on unit state, separate the read check from the mutating action and document that the action requires the correct user context.

### 2026-06-07 — CI failure monitors and repair timers are separate loops

- The Gmail-based GitHub CI monitor detects and files failure emails; when repair triggering is enabled, it should schedule `ci-repair-agentic.service` with a delay rather than starting it inline.
- Keep the delay long enough for the change-making agent or human to finish the current push before the autonomous repair pass scans for remaining failures.
- When a user expects "fixed" notification emails, the monitor needs an explicit resolved-state check against GitHub Actions plus an opt-in recipient such as `GITHUB_CI_FIXED_NOTIFY_TO`.
- A repaired repo should only be announced as fixed after a later default-branch SHA has completed green, not merely because an older push workflow was green while a scheduled workflow failed on the same SHA.

### 2026-06-07 — CI monitor email filing should mirror intake's processed/notify split

- Inbound GitHub CI failure emails should be filed out of INBOX into a processed folder after parsing, not merely copied to a Gmail label.
- Monitor-generated notification emails should use a separate notify folder and a grace window before filing so device notifications have time to fire.
- Processed failure filing can mark messages read; notify filing should not mark generated notification emails read.
- Fixed-CI notifications should be gated on the new processed-folder filing timestamp, not historical label-copy state, so enabling the feature does not back-send notifications for every old failure in the monitor state file.

### 2026-06-07 — Disable working-tree timers while editing their scripts

- User-level timers installed from this repo execute the checked-out working tree, not only committed code.
- Before editing a timer-owned script such as `monitor_github_ci_emails.py`, stop the corresponding user timer; restart it only after validation and push.
- This avoids a live timer running partially implemented code and causing duplicate emails or other side effects.

### 2026-06-07 — Generated CI notifications should be digestable separately from inbound GitHub mail

- The Gmail CI monitor can file inbound GitHub failure messages, but generated fixed-CI notices should support digest queueing so a burst of repaired repos does not become a burst of outbound email.
- Keep the distinction clear: GitHub-originated failure emails may still need GitHub/Gmail-side filtering, while monitor-generated notifications can be controlled in repo code.

### 2026-06-08 — Reuse `crew-chief` for local multilingual translation before paying for API translation

- When a repo only needs literal translation of non-English OCR or email text, default to the shared local `crew-chief` Ollama service instead of a paid API path; this keeps token usage and recurring fees down while preserving a consistent portfolio-wide local inference surface.
- Keep the local translation output as secondary metadata and preserve the original source text separately for audit/debugging; deterministic parsing and higher-trust correction flows should remain the source of truth for totals, currencies, and other transactional fields.
- When integrating from another repo, prefer importing `crew-chief`'s stdlib-only client from the sibling checkout rather than re-implementing another ad hoc Ollama HTTP wrapper.

### 2026-06-09 — Prefer `intake translate` for receipt-domain translation reuse

- When another repo needs English translation of receipt OCR text or receipt images, prefer shelling out to `intake translate text|receipt --json` instead of cloning receipt-specific OCR/translation prompts in each repo.
- Use the owning application's audited backfill command for historical
  receipt locale/translation cleanup so database updates, sidecars, and
  downstream private analytics sync stay on reviewed repository paths rather
  than in one-off notebooks or ad hoc scripts.
- Keep `crew-chief` as the generic local LLM substrate; use `intake` as the receipt-domain service layer that wraps receipt OCR, locale hints, sidecar syncing, and safer backfill policy.
- Treat example/local configuration separation as a validated invariant, not a
  naming convention. Network examples should use IANA documentation ranges or
  explicit placeholders, and repository checks should reject private or known
  deployment values in tracked example files.

### 2026-07-26 — Gitignore is not replication authority

- A Git-ignored path is only absent from ordinary Git snapshots; that does not
  authorize another process to read, back up, or replicate it. Enroll ignored
  state through exact private selectors with explicit size and file limits.
- Assign each selected path to exactly one protection level. Highest-sensitivity
  mesh-only data must never fall back to a hosted destination, and a nearby
  node is only a route—not proof of writer authority or safe failover.
- Bind backup tools to immutable staged bytes and explicit credentials. Hashing
  a live pathname before handing that pathname to another process leaves a
  symlink/rename race that can copy data outside the reviewed selection.

### 2026-07-27 — Backup acknowledgement is not portable restore proof

- Archive a canonical manifest inside the client-encrypted snapshot and bind
  committed state to that manifest. Paths, sizes, original modes, and content
  hashes are portable evidence; inode, device, UID, GID, and timestamps are
  host-specific capture metadata and must not define cross-node identity.
- Prove recovery by checking repository data, restoring the exact snapshot
  recorded by committed state into a new private directory, and rejecting
  missing, extra, linked, traversing, or hash-mismatched nodes. A successful
  backup process and a syntactically valid snapshot ID are only acknowledgements.
- A backup repository's newest snapshot is not the transaction commit record.
  Treat the locally committed state generation and its full snapshot IDs as
  authoritative, inspect each exact ID and its identity tags, and restore that
  exact snapshot. Newer below-quorum snapshots are uncommitted orphans and must
  not invalidate proof of the last committed generation. Exercise this with a
  second real generation and disjoint below-quorum orphan regressions.

### 2026-07-28 — Podman is a node runtime, not the WireGuard mesh

- Put WireGuard on each native Linux host and bind a rootless Podman target only
  to the private address that host actually owns. Podman bridge networks are
  local container networking; they do not establish multi-host membership,
  routing, failure-domain independence, or writer authority.
- Treat macOS Podman Machine as a container-verification environment unless
  host-to-VM routing is separately designed and proven. Its containers run in
  a Linux VM and cannot be assumed to bind the Mac's WireGuard interface.
- Render one target-specific Quadlet bundle at a time and omit `[Install]`
  until activation has a separate reviewed host/network gate. Replacing a
  Podman secret does not update an existing container, so key rotation must
  recreate the target before the old credential is revoked.
- Pass rendered `.container` and `.volume` files through the real Quadlet
  generator, not only string assertions. Keep full credential validation,
  host-key/`known_hosts` binding, and bounded storage capacity as explicit false
  manifest gates until an activation workflow can prove them transactionally.

### 2026-08-11 — Cross-repo coordinators should stage inputs, not fork security renderers

- Keep each security-sensitive renderer in its owning repository and invoke its
  current public CLI unchanged. Copying renderer code into an orchestrator
  creates an unaudited fork and makes later safety fixes inconsistent.
- Probe the exact sibling CLI contract and record the worktree commit, dirty
  state, and renderer-source hashes in every immutable generation. If the
  expected flags or artifact shape change, fail closed instead of bypassing an
  owning repo's path or validation boundary.
- Stage machine-specific inputs and aggregate evidence in owner-only ignored
  paths. Treat a failed generation as consumed, and keep live activation in a
  separately reviewed workflow; render composition must not quietly become
  service, firewall, credential, network, or failover mutation.
- Prove the composition with an allowlisted, networkless, read-only container
  that runs the real owning CLIs. Synthetic namespace-local interfaces and
  credentials can exercise exact binding and Caddy validation, but the test
  must state that it does not prove macOS service activation, a real tunnel, or
  writer authority. Cover both successful and failed generation immutability,
  not only the happy-path artifact text.

### 2026-08-11 — Optional coordinator slices must gate the whole owned dependency path

- A strict capability switch must gate its filesystem prerequisites, sibling
  source/API probes, staged inputs, child invocation, logs, artifact checks,
  and output immutability boundary together. Skipping only the child still
  leaves a nominally disabled capability blocked by or coupled to host state.
- Keep adjacent capabilities on separate booleans and test the asymmetric
  case directly. For Snowbridge on Air, native SMB disabled plus web enabled
  must omit every SMB/PF render artifact while retaining the reviewed
  loopback `:8080` web edge.
- Require the new boolean explicitly instead of supplying a parser fallback.
  Record a disabled capability and its reason in immutable evidence; disabled
  means “not audited or rendered,” never proof that the omitted host surface is
  safe.

### 2026-08-29 — Regenerate accepted-secret baselines after a history rewrite

- Gitleaks fingerprints bind findings to commit IDs, so any filter-repo rewrite
  invalidates the matching baseline even when a finding's content is unchanged.
  Regenerate the baseline from the rewritten full history, then validate a second
  full-history scan with that new baseline before publishing it.
- A baseline file may be scanned by a custom rule itself. Preserve and validate
  those resulting accepted fingerprints rather than hand-editing the baseline or
  disabling the rule; the post-regeneration scan is the stability check.

### 2026-08-29 — Empty Bash-3 arrays need guarded iteration under nounset

- Bash 3 treats direct expansion of an empty array in a `for` list as unset
  when `set -u` is active, even though its length can be read safely. Use a
  conditional array expansion or a length guard for no-op inventory paths, and
  retain an empty-inventory regression test for every scheduled audit wrapper.

### 2026-10-10 — Finished work leaves residue that nothing collects; purge it on a schedule, and only what is provably done

- Every merged PR leaves a local branch, every agent session leaves a
  worktree, and every container build leaves dangling layers. None of it is
  wrong when created and none of it is revisited. Seven weeks of normal work
  left about 60 worktrees, 105 local branches, six merged remote branches, a
  forgotten VM, and 10 GB of unused images on one workstation, and separating
  the handful that still mattered from the rest took a manual sweep.
- A merged pull request is not proof a branch is finished: commits can follow the merge. Compare the tip with what the
  PR merged. Clean both ends: the host's delete-on-merge setting for origin, a scheduled purge for checkouts.
- Tooling: `scripts/portfolio_purge.py`, scheduled weekly through
  `config/clockwork/portfolio-purge.toml`. It is a dry run unless `--apply` is
  given, and it builds on `scripts/branch_inventory.py` rather than
  re-deriving "is this merged?".
- Remove only what can be shown to hold nothing. A branch goes when it is
  `merged` or `redundant`. A worktree goes when it is clean, unlocked, on such
  a branch, **and** older than an age guard — a worktree created a minute ago
  from `main` is also clean and "merged", and is someone's work about to
  start. `needs-pr`, `open-pr`, `closed-pr` and `diverged` are decisions, never
  cleanup; the purge's "kept" list is the review queue.
- Inspecting state must not change it. A plain `git status` refreshes and
  rewrites the index, so a tool that checks cleanliness that way resets the
  very timestamp it then reads to judge age, and every worktree looks new. Use
  `git --no-optional-locks status`, and take age from `HEAD` and its reflog,
  not from the index.
- Push a worktree branch under its own name. A local `worktree-foo` pushed as
  `feat/foo` cannot be matched to its PR by head name, so once the PR merges
  nothing links the two. After a history rewrite such a branch also conflicts
  with `main`, classifies as `diverged`, and is kept forever; each one then
  needs a person to confirm the PR by hand.
- Keep the default scope local. Deleting branches on `origin` and pruning
  container images reach beyond the checkout, so they are opt-in
  (`--remote-branches`, `--images`) rather than part of the scheduled default.
- A scheduled job that shells out needs its `PATH` stated. launchd starts jobs
  without Homebrew on the path; here that would not fail, it would silently
  drop `gh`, fall back to git-only classification, and stop recognising
  squash-merged branches. Set `PATH` in the manifest's launchd environment.
- Remove a repository's worktrees before moving it. A linked worktree and its
  admin record point at each other by absolute path, so a move breaks both;
  `git worktree prune` then drops the records and the directories stay on
  disk, unlisted, where no git command will ever report them. The purge
  detects these under `.claude/worktrees` and reports whether each one's
  contents are already in git, but it does not delete them: with the link dead
  git cannot vouch for the directory, and removing files on outside evidence
  is a person's decision.
- A scheduled job that drives an outside CLI breaks when that CLI drops a
  flag, and the failure looks like any other failed run. The agentic jobs
  passed `codex exec --full-auto` for months after `codex` removed it; every
  run exited 2 during argument parsing and nobody saw it for four months.
  When a scheduled job fails the same way twice in a row, read the error
  instead of waiting for it to clear, and check `systemctl --user --failed`
  after updating tools the jobs depend on.
- Find repositories by `.git/HEAD`, not by a directory named `.git`. A
  sandboxed agent given the portfolio root as a writable directory can leave
  empty `.git`, `.codex` and `.agents` folders there as read-only mount
  points. Every `find -name .git` scan then reports the portfolio root as a
  repository. With GNU `find`, adding `-exec test -f "{}/HEAD" ';'` needs an
  explicit `-print`, because any `-exec` turns off the implicit one.
- Bash reads a script as it runs, not all at once. Editing a script while a
  scheduled job is still executing it (on 2026-10-16 a daily discovery job,
  mid-discovery) shifts the bytes under bash's saved offset, so when the
  current command returns it can run half a line. Check
  `systemctl --user is-active <unit>` before editing a script a timer runs;
  if it is active, restore the original bytes and apply the change after the
  run ends, or replace the file atomically (write a new file, then `mv`).
- Pushing any commit that adds or changes `.github/workflows/` needs the gh
  token's `workflow` scope, and the agent shell has no usable SSH key. The
  missing scope blocked pushes three times (two fix branches in September,
  the first push of a new repository on 2026-10-16). Check `gh auth status`
  for `workflow` before such a push, and if it is missing ask the user to run
  `gh auth refresh -h github.com -s workflow` instead of trying SSH.
- Run checks and the push as separate commands. On 2026-10-16
  `pre-commit run ...; git push` pushed a branch whose formatter check had
  just failed, because `;` does not stop on failure. Read the check result,
  fix and commit, then push.
- Registering a repository as private makes its name private everywhere at
  once. On 2026-10-16 a lesson and a public utility's code named a project
  hours before its repository was created and registered private; the
  privacy hook then flagged the lesson. Before naming a project in a public
  repository, check whether it is or will become private, and keep any
  per-service wiring (pins, icons, hostnames) in the ignored local registry
  rather than in public code.
- Before calling a Python project ready for PyPI, build its wheel from a clean
  tracked export and inspect what it contains. Then check documented install
  paths and optional features from that installed layout: editable installs
  can hide repo-relative config, sibling-checkout imports, and scripts that
  never enter the wheel. A publish workflow and passing source-tree tests do
  not establish that the released package works for a fresh user.
- For a first PyPI release through GitHub Actions, register the pending Trusted
  Publisher in an authenticated PyPI account before publishing the GitHub
  release. An unfamiliar browser can require email confirmation after either
  an authenticator code or a recovery code, so a recovery code does not solve
  a missing confirmation email. Use an already authenticated browser for the
  account-side registration when new-device confirmation is unavailable.
- PyPI trusted publishing rejects OIDC tokens from reusable workflow publish
  jobs. Use a reusable build job, then download and publish in the repository's
  own workflow job. PyPI currently allows only three pending publishers per
  account, so publish registered projects before adding more. Its publisher
  form can reject a distribution name as too similar even when the project
  JSON endpoint returns 404. PyPI also rejects direct Git URL requirements in
  optional dependency metadata; validate built metadata before a release.
- Seed new repositories from `docs/templates/`, not from another repository's
  copy: a public repo's `secret-scan.yml` without job `permissions` made the
  first PR of a new private repo fail with `403 Resource not accessible by
  integration` before gitleaks scanned anything. The template now grants
  `contents: read` and `pull-requests: read`. Treat any failed required check as
  blocking even on a docs-only first PR; confirm every check passed before
  merging.
- **Benchmark local inference only on an idle GPU, and compare like with like.** A long-running GPU job (an upscaler, a transcode) halves generation speed without changing memory use, and a model that does not fit is silently split onto the CPU by Ollama: `qwen3:32b` measured 7 tok/s on Ollama defaults and 29.7 on a configuration that fits. Reserving GPU memory does not reserve compute. Record GPU memory, placement, and the other GPU processes with every result.
- **Tests that exercise path-safety checks must not build their tree under `/tmp`.** The mesh, roaming, access-bundle, sidecar and quadlet code refuses a working directory with a group- or world-writable ancestor, and `/tmp` is one, so the suites failed in full (18 tests in one repo, 79 in another) while hosted CI, whose temp directory differs, stayed green. Give the suite a private (0700) base under the user cache: a `conftest.py` hook in pytest repos, an exported `TMPDIR` in shell wrappers. Do not use a directory inside the repository for it: the renderers treat paths in a Git worktree differently and shell out to `git`.
- Portfolio catalog reconciliation can be blocked by a registered linked worktree or a checkout with extra/unverifiable remotes. After reviewing those paths, use `reconcile --skip-linked-worktrees` and/or `--skip-unverified-checkouts`; skipped checkouts receive proposed paths, so review the plan before materializing.
- **Check which systemd scope a service runs in before handing the user a restart command.** `/proc/<pid>/cgroup` ending in `user@<uid>.service/app.slice/<unit>` means a user unit, so `sudo systemctl restart` reports "unit not found". The agent shell has no session bus, so `systemctl --user` fails there until `XDG_RUNTIME_DIR=/run/user/<uid>` and `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/<uid>/bus` are set; with them the agent can restart user units itself, with no sudo hand-off.
- **A scripted text replacement must prove it matched.** `s.replace(old, new)` does nothing when `old` is not there, and the script still "succeeds". The usual cause is that a formatter (ruff-format, black) already rewrapped or reflowed the target after an earlier edit, so a string copied from memory no longer matches. In a patch script, `assert old in s` (or `assert s.count(old) == 1`) before replacing, and read the surrounding lines of the file as it now stands instead of the text you wrote earlier. The failure otherwise shows up later as an unrelated-looking test or a missing feature. For several edits to one file, prefer the Edit tool, which refuses a non-matching string.
- **Publish a set of files by staging a directory and renaming it.** Writing `a` then `b` straight into the output can leave only `a` after a crash, and a "refuse to overwrite" check then blocks every retry. Write the whole set into a private sibling directory (`.<name>.staging-<random>`, owner-only, files fsynced), fsync it, then `os.rename` it to the final name, which is atomic and fails if the target appeared meanwhile, and fsync the parent. The output then either does not exist or is complete. A crash can only leave a staging directory, so clean those up on the next run, conservatively: a real directory of yours, exact name pattern, owner-only, older than an hour, holding only the files you write; never follow a symlink or empty a directory with anything else in it. Test it by simulating the crash (patch the cleanup out and make the rename raise a `BaseException`), and check that the new tests fail against the old code. Reference: `short-circuit/scripts/render_roaming_policy.py`.
- **Run a worktree's tests against the worktree, not the live checkout.** When a package is installed editable from the live checkout, `python -m pytest` in a worktree imports the live source, so a new test fails against old code (or an old test passes against new). Check `python -c "import pkg; print(pkg.__file__)"` and run with `PYTHONPATH=src`. Related: a user-scope `systemctl --user` call from an agent shell needs `XDG_RUNTIME_DIR=/run/user/$(id -u)` and the matching `DBUS_SESSION_BUS_ADDRESS`.
- **Only one process may read a Signal account with `signal-cli receive`; it hands each message to whichever process asks first.** The crew-chief listener polls the account for commands, and it was consuming the 2FA code replies the finance downloaders were waiting for ("No Signal reply received" with a phone that had replied). Two readers need a handshake: a downloader writes `$XDG_RUNTIME_DIR/portfolio-signal-otp.json` (`expires_epoch`) while it waits, and the listener skips its `receive` until it expires. To check for this failure, run `signal-cli receive` yourself and look for "Config file is in use by another instance" in its stderr, then list every service that reads Signal. Reference: a private repository `scripts/shared/signal_otp_marker.py`, crew-chief `listener.signal_otp_in_progress`.
- **A scheduled browser job needs a display and a person who is awake.** A systemd timer has no `DISPLAY` (Playwright dies at launch with "headed browser without having a XServer running"), and a 2FA code relayed to a phone at midnight goes unanswered. Run such jobs under `xvfb-run` and at a time the person can reply.
- **Do not run the suite while a mutation harness is rewriting the source.** The harness edits the file in place and restores it afterwards; a `pytest` started in the same window imports the mutated code and fails (or passes) for the wrong reason, which reads as a flaky new test. Start the harness detached, wait for its `DONE` line, then run anything else against that tree.
- **A scripted fake that repeats its last outcome can hide over-eager error handling.** A wait loop that should recover only from a closed-page error was mutated to recover from any error; the test still passed because the fake raised the same `ValueError` again on the next call. Script a distinct success after the error (`(ValueError(...), False)`), so a handler that wrongly swallows it returns a different answer than the correct code raises.
- **A branch no test can reach may be dead code, not a missing test.** Coverage showed a block that only ran when the URL held `cf_chl`, `__cf_chl`, or `cloudflare` plus `challenge`; an earlier check already returned for exactly those URLs. Prove the earlier check subsumes it, delete the block (stating "no behaviour change" in the pull request), and replace any test that passed only because of it with one for the behaviour that remains. Reference: `windshield/src/windshield/challenge.py`.
- **An error message that includes a URL must drop the query string and any userinfo.** A DNS updater put its whole update URL into the exception for a failed request; update URLs commonly carry a secret token in the query (`?token=...`) or `user:password@`, and the message is printed to stderr, where cron mail and logs keep it. Show scheme, host, port and path only (`urlsplit`), and prove it with a test whose URL carries a canary secret. A portfolio scan for `{url}` in raised or printed messages found no other instance. Reference: `short-circuit/scripts/update_mesh_ddns.py` (`_redacted_url`).
- **Validate a file's type positively before publishing it; never treat "not recognised" as "raw bytes of the expected kind".** Two exporters staged a CA certificate on a share other devices read, and returned any file without a PEM certificate header as raw DER, so passing the CA's private key (which sits beside the certificate) by mistake would have published it. Refuse any `PRIVATE KEY` marker, and accept DER only when it has the right structure (a certificate is `SEQUENCE { SEQUENCE ... }`, a PKCS#8 or RSA key is `SEQUENCE { INTEGER ... }`), including the DER inside a PEM wrapper. Reference: `snowbridge/scripts/export_caddy_root_profile.py` and `export_caddy_mtls_profile.py` (two copies, kept in step by a comment).
- **Secret scanners flag synthetic test secrets; do not weaken the scanner.** gitleaks' `generic-api-key` flagged a test canary named `SECRET`, and `detect-private-key` plus gitleaks' `private-key` flagged a literal PEM block used as test data. Name the canary `CANARY` with an obviously fake value (`canary-not-a-real-credential`), assemble PEM marker lines at runtime (`"-" * 5 + "BEGIN " + label ...`), and use plain-text bodies such as `not a real key - test data only`. Run `pre-commit run --all-files` before the push, because the failure otherwise shows up only after the commit.
- **Check a fake against the real implementation before calling a failure a bug.** A career-mail test failed with `TypeError: object of type 'NoneType' has no len()` because the fake body extractor returned `None` for a missing HTML part; the real shock-relay returns an empty string. Read the real function (it is usually a sibling checkout) and make the fake match, and say in the pull request that you checked.
- **A script that defines a dataclass cannot be loaded by file path alone.** `importlib.util.spec_from_file_location` followed by `exec_module` fails inside `dataclasses` (`sys.modules.get(cls.__module__)` is `None`) unless the module is first registered in `sys.modules`. Import it the way the repo's other tests do (`from scripts import name`, with `pythonpath = ["."]`), which also makes coverage see it.
- **Test set-ordering assumptions with `PYTHONHASHSEED`.** `list(some_set)[-500:]` "keeps the newest 500" only by luck, and a test asserting the newest id survived passes or fails with the string-hash seed. Run such a test under two or three seeds before trusting it, and keep insertion order with a dict.
- **A file derived from a secret is as sensitive as the secret; create it owner-only before writing, not after.** A WireGuard monitor regenerated a QR code of the client profile (private key included) with `qrencode -o`, which honours the umask, so the PNG was world-readable while the profile itself was `0600`. Open the destination with `os.open(path, O_WRONLY | O_CREAT, 0o600)` plus `fchmod` first (a tool that writes into an existing file keeps its mode), and apply the same rule to exports, bundles, and caches. Reference: `snowbridge/scripts/check_wireguard_endpoint.py`.
- **"Rename the old file aside, then move the new one in" is not atomic publication.** Between the two renames nothing exists at the final path. Keep the old file in place: make the backup a hard link (fall back to a copy where links are unavailable) and `os.replace` the new file over the original. Refuse a backup name that already exists, because two runs in the same second otherwise overwrite the earlier backup. For files that matter (vaults, `/etc/fstab`, key-bearing profiles) also write via a temp file in the same directory with the original mode, and remove the temp on failure. Reference: `snowbridge/scripts/keepass_cold_start.py`.
- **Identity checks (`a in b`, `len(set(x)) == len(x)`, "is this the master?") must compare resolved paths.** A symlinked directory presents the same file under a second name and passes a lexical comparison. The same applies to path-traversal checks: `Path.exists()` is false for a dangling symlink, so test `is_symlink()` too, or a link component slips through.
- **Default arguments bind when the function is defined, so patching the module attribute afterwards does not replace them.** `run_monitor(..., public_ip_detector=detect_public_ip)` kept the original function, and a test that patched `module.detect_public_ip` made a real network request (and printed the machine's public address). Patch the boundary the default calls (`urllib.request.urlopen`, `subprocess.run`) or pass the dependency explicitly, and run new tests with the network blocked or watched.
- **A cache guarded by truthiness (`if cache and fresh:`) never caches an empty or failed result.** A status page cached its public-IP lookup that way, so a disconnected, offline host waited out a 5 s timeout, under a lock, on every poll. Guard on the timestamp (initialise it to `-inf`) and test a falsy result explicitly.
- **A request handler's catch-all turns client mistakes into 500s.** Invalid JSON, non-UTF-8 bytes and a non-numeric `Content-Length` raised `ValueError`, fell through to `except Exception`, and returned 500; `rfile.read(length)` also trusted the header with no cap. Convert parse errors to the handler's client-error type (400) at the point of parsing and cap the body size. Reference: `nordility/src/nordility/web.py`.
- **A test must not depend on an account or service that exists only on the developer's machine.** A bundle test used the default owner `snowbridge`, passed locally, and failed in CI because the runner had no such account. Pass the owner and group explicitly (`ME`, `MY_GROUP`) and treat a failure on one CI leg as a signal about the environment, not noise.
- **Exception attributes may exist only on the newest Python.** `tomllib.TOMLDecodeError.lineno` appeared in 3.14; reading it crashed on 3.11-3.13, and only the 3.12 CI leg showed it. Read such attributes with `getattr` and a fallback, and test the fallback with a stand-in exception type that lacks them.
- **Prove a new test fails against the old behaviour, because a test can pass for the wrong reason.** Examples from one wave: `RLIMIT_FSIZE` was hit by pytest's own capture file (use `capsys` instead), a `tmp_path` under `/tmp` tripped a path-safety rule before the code under test ran, and a mock's `__getitem__` made an unreachable branch look covered. Mutate the guard you meant to test and confirm a test goes red; two or three equivalent survivors are normal, an unexplained one is a missing test.
- **Comparing `Origin` with the request's own `Host` does not stop DNS rebinding, and neither does a CSRF token.** A page on an attacker's hostname that resolves to a loopback address sends that hostname as both `Host` and `Origin`, so the pair matches; once the page counts as same-origin it can also fetch the CSRF token and read every GET. Seven portfolio web services had this shape (Clockwork, session-control, magneto, the global theme writer) or no check at all (intake and two private services). The defence is an allow-list of the `Host` values a service answers to (loopback plus its own registered name), checked first and for every method, with forwarded headers never authorising anything. Test it with a rebinding request that carries a valid token and a matching `Origin`, and confirm it fails against the old code.
- **Fix a class of security bug once, in the shared seam that is already vendored everywhere.** `themes/portfolio_site.py` already reaches every enrolled web repo and already knows each site's hostname from the owner-only central store, so the host check lives there (`Site.host_allowed`) and each service adds one call; no private hostname enters a tracked file, and a proxied service needs no extra setup. Roll out in lockout-safe order: make sure the store knows the name before restarting the service, then verify with `curl -H 'Host: ...'` for loopback, the registered name, a rebinding host and a look-alike (`name.evil.example`).
- **A script that is started by path needs a subprocess smoke test.** Unit tests put the folders they need on `sys.path`, so a new `import` that only works from the test's environment passes CI and then fails under systemd. The theme writer's new `import portfolio_site` (in `themes/`, not `scripts/`) died at startup this way. Run the script as a program from an unrelated directory (`--help`) and check it fails without the fix.
- **After an interrupted fast-forward or a reboot, check for zero-byte tracked files before restarting services.** `git status` shows ordinary modifications; `git ls-files -z | xargs -0 stat -c '%s %n' | awk '$1==0'` (ignoring files that are empty in git) finds the truncated ones, and `git checkout HEAD -- <files>` restores them when the working copy has no content to lose. A reboot also clears `/tmp` scratch, so keep helper scripts in the session scratchpad, and never chain a state-changing git command after `;` following a `cd` that can fail.
- **A fallback that swallows its error is invisible until someone asks why results are poor.** A local-model summariser fell back to a deterministic result on any failure and said nothing, so a batch with a dozen failures looked identical to one with none. Log a warning with the reason where the exception is caught, and keep a structured retry record when the work can be redone. Convention: `docs/python-logging.md`.
- **A verification that sends one request proves little.** A forwarder in front of a pod passed `verify.sh` and then died on the first real page load: `systemd-socket-proxyd --exit-idle-time=0` starts a service per connection, about fifteen at once tripped systemd's start-rate limit, the socket failed, and Caddy answered 502. Verify with a burst (dozens, concurrent) and check the listener is still up afterwards, and give such units `StartLimitIntervalSec=0`. See `docs/deployment-modes.md`.
- **`python3 -P` needs Python 3.11, and `|| true` around reading a config turns that into a silent wrong answer.** On 3.10 the flag failed, the swallowed error left the deploy mode unset, and the script quietly chose `dev` and ignored the config file. Use `python3 -I` in host scripts (it exists on every supported version), never hide a config read, and let CI's oldest Python run the script tests.
- **systemd and kubectl read the same env file differently.** `KEY="a b"` is valid for systemd (quotes stripped); `kubectl create secret --from-env-file` keeps the quotes, so a pod got `"cn:...` and refused to start. Parse the file the way systemd does before it reaches a Secret, and pass it through a private temp file, not the command line.
- **A container's clock is UTC, so anything grouped by local day or hour shifts.** A pod's `summary.json` bucketed plays by UTC days while the host's used local days; the files matched in size and differed in content. Pass the host's timezone in, and compare the pod's output with the host's on the same data before the switch.
- **Build images only from committed source.** The pod runs the image and the host runs the checkout; uncommitted work in the checkout made the two write different summary formats, and the pod overwrote the richer one that a dashboard read. Refuse to build from a dirty `src/` unless told, and merge in-progress work before a cutover.
- **Never set `fsGroup` on a pod that mounts real host files, and remember `chcon` is not permanent.** On a `local` volume Kubernetes recursively re-groups the files. Containers also cannot read home-directory files under SELinux until the folder is labelled `container_file_t`; a system relabel (`restorecon`) silently undoes it, so make the apply script check the label and refuse.
- **Hand work over only after the new copy is proven, and never run two copies of a worker.** Two listeners on one mailbox answer every message twice. Stop the old copy before the new one can start (and disable it, not just stop it, or it races at the next login), start the new one suspended or scaled down until verification passes, and on any failure put the old one back. Test the order and the restore with recording stubs, then break each on purpose to see the test fail.
- **`pre-commit run --all-files` checks only files git tracks, and `ruff-format` and `black` disagree about a long `assert condition, "message"`.** New files must be staged first or the hooks pass over them and CI fails. When the two formatters undo each other (one hook always "fails"), do not retry: rewrite the assertion as a comment plus a plain `assert`, then confirm two consecutive clean runs.
- **Read every check by name before merging, not a count.** A merge went ahead on "3 not passing" that were the three test jobs, because the count was never opened; the next PR had to repair `main`. List the checks with their results and confirm none is failing or pending.
- **`trap ... ERR` does not run for failures inside shell functions unless `set -E` is on.** A hand-over script put its restore trap before a call to `bridge on` and `install_dropin`, both functions; with plain `set -e` a failure inside either exited without restoring, which would have left a service pointed at a sandbox that never came up. Use `set -eEuo pipefail` in any script with a restore trap, and write a test that makes each function fail.
- **A file made by a tool that does not set the executable bit fails at the worst moment.** A `verify.sh` written by an editor tool was committed as mode 100644; `deploy.sh k3s up` built, applied and brought up the bridge, then stopped with "Permission denied". The restore trap kept the host safe, which is what it is for. Test that every script under `deploy/` is executable, and check `git ls-files -s` for 100755.
- **A dry run must not change anything, and a test must prove it with data in the queue.** A digest sender's `--dry-run` popped the queued notifications and never returned them, so it deleted them; and a verification that compared "0 entries before, 0 after" could not have seen it. Queue a real entry before checking that a read-only mode leaves it alone.
- **Sandbox the risky step, not the whole service, and make the sandbox hold nothing.** An intake daemon holds a mailbox, API keys and other repositories, so moving it into a pod would widen the pod's reach; only its PDF, image and video parsers read attacker-shaped files. Run just those in a pod with no network, no environment, no secrets and none of your files, return text or PNG bytes so the host never decodes the result, fail closed when it is unreachable (never fall back to local parsing), and switch the service over with one removable systemd drop-in after the pod is verified.
- **Never prove a job against live outputs it can overwrite, and a best-effort step must not write "nothing" over something.** A trial of a refresh pod with no broker credentials ran against the real exports folder; its order step failed on every source and replaced the order history with an empty file. Prove a job against a scratch copy of its outputs, give a step that "never fails the run" the rule that a run with nothing to add writes nothing, and let only the component that holds the credentials own the file.
- **`curl`'s resolver (c-ares, behind `curl_cffi`/yfinance) gives up on the first refused DNS query, glibc does not.** With a DNS-name egress allow-list, the pod's search-domain variants (`host.ns.svc.cluster.local`) are refused, and c-ares reports "DNS server refused query" instead of trying the real name. Set `dnsConfig.options: ndots 1` on pods that use such clients; a stdlib `urllib` client never showed it.
- **A hand-over that silences its own disable step is not safe.** `systemctl --user disable --now ... || true` also hides a missing user bus (ssh and cron shells). After it, check the timer is inactive and stop if not, so the host timer and the CronJob never both run.
- **A scheduled job's host unit may carry guards and post-steps a CronJob cannot reproduce; keep the timer and move only the work.** A weekly download-and-plot refresh ran under the job guard, resource-arbiter limits and a post-step that opens a pull request with the host's GitHub credentials. A CronJob would have skipped all three. The `triggered` kind keeps the timer as the trigger and swaps only `ExecStart`, through a removable drop-in, for a script that runs one Job from a suspended CronJob template and exits with its status. Before moving any timer-driven job, list its drop-ins (`systemctl --user cat UNIT`).
- **New top-level folders (`deploy/`, `config/`) can break `pip install -e .` in a script-style repository.** setuptools' flat-layout discovery refuses to guess among several top-level folders, so CI failed in every Python version of a repo with no package. Declare `[tool.setuptools] py-modules = []` when the repository installs no package.
- **A scaffold must not assume where the repository sits.** The generated build script looked for crew-chief next to the repository, which is true only under `util-repos/`; from `research-repos/` the push failed. Search both locations and honour `CREW_CHIEF_DIR`.
- **Declare what the code imports.** A refresh script imported matplotlib that neither `requirements.txt` nor `pyproject.toml` listed; it worked only because the host's system Python had it, and the image build exposed it.
- **systemd sorts drop-ins by name, digits before letters, and the last `ExecStart=` wins; check the effective value, do not assume.** A trigger drop-in named `99-` still lost to a unit's own `local.conf`, so the host script kept running while the hand-over reported success. Name such a drop-in `zz-`, and after installing it read `systemctl --user show UNIT -p ExecStart` and undo the drop-in if it does not name the new runner.
- **In Cilium on a single-node K3s, the `cluster` and `kube-apiserver` entities include the host; a deny on either also denies a port you allowed on the host, and deny beats allow.** A pod that needed exactly one host port had its allow silently dropped ("policy denied by denylist") until both were removed from the deny list. For such a pod rely on the default-deny that any egress rule creates plus a port-limited `toEntities: [host]` allow, and probe the host's other ports (SSH, the API on 6443) from a pod with the same labels.
- **A host service that listens on loopback only can still serve a pod: forward a user socket on the node's pod-network address.** A `systemd-socket-proxyd` socket on `cilium_host` (with `FreeBind=yes`, so it can start before K3s creates the interface) forwards to `127.0.0.1`, adds no LAN listener and keeps the service's own loopback whitelist satisfied, since the request arrives from loopback. Re-run the hand-over if K3s is reinstalled and the address changes.
- **Never carry a secret through `kubectl create secret --from-env-file` if it can contain quotes, spaces or backslashes.** The file format keeps quotes literally. Write one file per value and use `--from-file=DIR`; keys are the file names and values are exact.
- **A probe that reaches the pod by its own address trips a Host-header guard.** Apps that refuse any Host but loopback or their registered name (a DNS-rebinding guard) answer the kubelet's readiness probe with 403; send `Host: 127.0.0.1` in the probe.
- **The scaffold's address check must read the table, not the prose.** It treated the doc's own example command as a claim on `10.43.0.62`.
- **A bulk change across many private repositories can exhaust GitHub Actions minutes, and the failure looks like a broken change.** Roughly 100 pull requests in a day left nine private repositories' jobs "failed" with no steps and no logs (annotation: "recent account payments have failed or your spending limit needs to be increased"). Check the annotations before debugging code, batch private-repository pull requests, and prefer public repositories (free minutes) for the first wave.
- **`gh pr create` in a checkout that has an `upstream` remote can target the upstream project.** A vendored-fork checkout tried to open a pull request against the third-party project; GitHub refused it, which is luck. Always pass `--repo OWNER/NAME` and `--head BRANCH` in automation.
- **A directory with a `.git` file is a linked worktree, not a repository.** Counting `*/.git` double-counted two worktrees of one repository (and their "shared description" was one repository's). Dedupe by `git rev-parse --git-common-dir` or the remote URL before counting or rolling out.
- **Gate every automated merge on named checks and the head SHA, and hold on anything else.** The rollout's merge pass merged only when every non-skipped check passed and the remote head equalled the pushed commit, so nine billing-blocked pull requests were held instead of merged over red.
- **Put a community-health file in one place and let repositories inherit it.** The Code of Conduct existed in 20 different forms; one account-level Contributor Covenant 3.0 plus removal of the generic copies replaced them, and repository-specific rules stay appended under it.
- **A self-hosted runner pod is not a hosted runner: it has no `sudo` and none of the preinstalled tools.** Moving 19 private repositories' CI onto local runner pods failed first on `sudo apt-get install` steps (ShellCheck, age), a missing `ruby`, and a test that expects `/run/user/<uid>`. Put the tools a workflow actually calls in the runner image, make install steps conditional (`command -v tool || ...`), and run the real CI of one repository per workflow shape before enrolling the rest.
- **Reading a file through a command wrapper that strips output drops its trailing newline.** A rollout script that rewrote workflow files from `git show` output (stripped) removed every file's final newline, so `end-of-file-fixer` failed in all 18 repositories and looked like a runner problem. Keep file bytes intact when you rewrite them, and diff one repository's change before opening many.
- **An egress allow-list for CI needs the whole toolchain's hosts, not just the package index.** pre-commit's Go hooks build from source, which needs the Go download host, the module proxy and the bucket host that serves module zips. Find the missing host from the job's own error, not by guessing, and test the boundary with a probe pod after each change (`scripts/verify_k3s_arc_runner.sh`).
- **A probe that compares against a malformed target passes for the wrong reason.** A node address variable held both the IPv4 and IPv6 address, so two "blocked" probes tested a bad URL. Validate every probe target and report a skipped probe as skipped.
- **A comparison run must change one variable.** Moving the same 19 repositories' CI between runner families only by flipping one repository variable (`CI_RUNS_ON`) made the comparison clean: identical workflows, identical commits, same outcome per job. Script the flip and restore the variables afterwards, because the harness will not.
- **Compare job durations from `started_at` to `completed_at`, and say what is concurrency.** Queue time is not runner speed, and a 2-vCPU VM that runs 2 pods against a workstation that runs 4 is slower mostly because of that cap. Report both numbers and the sizing.
- **A failure that is identical on every runner is not a runner finding.** Hosted-runner jobs blocked by billing failed in 2-3 s on both sets; separate them from the runner results before reporting a pass rate.
- **A VM without a registry can still get a custom image over a verified, temporary SSH path.** Stream `podman save | gzip | ssh ... k3s ctr -n k8s.io images import -` with a throwaway key, the VM's host key obtained out of band (Run Command), a single-source allow rule, and the deny-all rule moved (Azure's minimum rule priority is 100), then restore and verify the rules. Cheaper than adding a registry for a pilot.
- **Tear a pilot VM down once the test is recorded.** Record the numbers in the runbook first (they cannot be reproduced after `destroy`), then destroy; a stopped-but-allocated VM still bills for its disk and public IP.
- **Codecov mail is GitHub mail, not Codecov mail.** The bot's report arrives from `notifications@github.com` as a pull-request comment notification, so a `from:codecov` filter finds nothing; match the sender GitHub uses and the "codecov[bot] left a comment" body. A monitor of mail the operator already receives must be read-only: filing or marking it would hide the operator's own notification.
- **A reusable workflow can read the caller's repository variables.** `install-check.yml` picks the self-hosted Linux runner from the caller's `CI_RUNS_ON` inside the matrix expression, so 19 private repositories changed behaviour with one change in `casonk/.github` and no caller edits; test it by pointing one private repository's pull request at the branch before merging, because a bad expression breaks every caller.
- **Azure has no macOS VMs.** Plan macOS CI legs on hosted runners, a Mac you own, or AWS EC2 Mac (24-hour minimum host); only Windows can move onto Azure, as a plain VM with an ephemeral runner, not as an ARC pod.
- **A custom runner broker needs three backstops, not one.** Release the cap slot only when the cloud confirms the VM is gone (a `deleting` state), retry stuck deletions in a separate reaper, and let the reaper delete anything past a time limit whatever the broker believes; a crash or a missed job event otherwise leaves a billing VM. Create each VM with delete options on its disk, NIC and public IP so one delete removes everything.
- **A baked image must be verified by running what jobs run.** The first Windows image installed Git for Windows but `shell: bash` failed because only its `cmd` directory was on the PATH; the bake now adds `bin` and `usr\bin` and runs `bash --version`, and every image change should be proved with a real workflow job before it is relied on.
- **`actions/scaleset` is the right primitive for a custom autoscaler.** It long-polls for demand and issues single-use just-in-time runner configurations, so there is no REST polling, no webhook and no registration token on the runner; pin the version that builds with your Go toolchain.
- **Default a billing template to off and name the opt-in.** `enable_template_vm` defaulted to true so the first bake worked, which made every later plain `plan` or `apply` want to recreate a billing VM; once the image existed the default became false and a rebake sets it explicitly.
- **Trusted Launch is all or nothing across template, definition and VM.** `az vm create` defaults to Trusted Launch, so the image definition must be type TrustedLaunch ("supported" and "none" are both refused), and VMs created from it must request Trusted Launch too; `--security-type Standard` needs a subscription feature registered, so do not rely on it. A definition's security type cannot change while it holds versions.
- **Wait for the VM agent before Run Command, and clean up what `az vm create` makes.** A new VM answers Run Command only after its agent reports Ready, and `az vm create` also makes a per-VM network security group unless `--nsg ""`; a bake script that can fail halfway must delete its VM, NIC, public IP, disk, NSG and any failed image version in a trap.
- **Back up what only one cloud holds, and prove the copy restores.** Golden images lived in one region and one replica on a credit-funded subscription; the backup downloads each disk through a never-printed read link, then decompresses and re-hashes the compressed file before it deletes the temporary disk, because a backup that has never been read back is a hope, not a copy.
- **Do not trust a CLI field name across versions, and never end an EXIT trap with `[[ test ]] && cmd`.** `az disk grant-access` returned `accessSAS` where the script asked for `accessSas` and got nothing; query both spellings. A trap whose last command returns 1 turns a clean `exit 0` into exit 1 under `set -e`; use `if`.
- **Pin what you can, record what you cannot.** Git for Windows and the runner are pinned by tag and digest; Ubuntu packages cannot be pinned (the archive drops old versions), so write a manifest into the image and keep a copy beside the backup.
- **Bulk and backup writes go to a spinning disk.** Here `/mnt/16tb-sata` (and the USB `/mnt/setup`) are HDDs; `/home`, `/mnt/4tb-m2` and `/mnt/4tb-sata` are flash. A script that writes hundreds of GiB must check the physical disk under its destination (through symlinks and LUKS/mapper layers; btrfs sources look like `/dev/x[/subvol]`) and fail closed, instead of trusting a default path.

### 2026-11-18 — Decide the storage medium before the first bulk write, and make the check mechanical

- A backup script wrote 158 GiB of raw disks to NVMe before anyone asked where they should go, and a survey of the rest
  of the workstation found the same pattern outside the repositories: a 2.4 TB dataset with no second copy filling an
  NVMe drive, and a download directory on the system disk. Nothing was wrong at the time each was created; the default
  was simply whatever disk was nearest.
- Bulk data (downloads, backups, archives, dataset mirrors, model stores) belongs on an HDD with a second copy. A script
  that writes it must look up the destination's physical disk (`lsblk -s -o TYPE,ROTA`, past symlinks and the
  encryption layer), refuse flash without an explicit override, and treat an unidentifiable disk as flash.
- A rule only written down is forgotten, so the audit enforces it: name bulk settings with the suffixes in
  `docs/bulk-storage.md` and `scripts/check_bulk_storage.py` flags one on flash. Moving data off flash is copy,
  checksum-compare, then delete only with the owner's go-ahead.

### 2026-11-19 — Discover what to back up instead of declaring it, and make the backup prove it can be read

- A survey found the portfolio's ignored local state (about 250 config and key files, several gigabytes of databases and
  records, four password vaults) backed up nowhere, while two backup designs existed on paper: a config store with five
  entries and a sidecar with no live policy. A per-file declaration list goes stale the day a new `*.local.*` file appears,
  and a design that cannot take the data (the sidecar accepts only public-registry repositories and SFTP targets) is not
  a backup however thorough its documentation.
- Discover the small, high-value set by pattern (one deterministic archive, so an unchanged state costs nothing), declare only
  the large datasets, and fail the audit when either backup is stale or unverified. A backup that stops running is invisible
  until the day it is needed.
- A generation counts only after it has been decrypted and read end to end, and a restore drill (files compared, databases
  integrity-checked) is part of finishing the work. Copy databases through their backup API, never as raw files.
- Every encrypted backup shares one failure: the key. Keep an offline copy of the age identity, or the backups are unreadable
  after the loss they exist for.

### 2026-11-20 — Start a timeout from the thing it bounds, not from a helper that can fail fast

- A wrapper waited 300 s after `kubectl logs -f` returned. When the log call failed at once, the clock began while the job
  had barely started and the wrapper deleted a healthy run. Take the deadline at job creation, size it to the job's own
  limit, and test the wrapper with the helper failing immediately.

### 2026-11-20 — A browser test must wait for the new state's own signal, not for something the old state already satisfied

- A smoke test clicked from one chart view to another and waited for `path.stk`, a selector the first view had already
  drawn, so it returned at once and read stale text; it failed only when the render lost the race. Wait for something only
  the new state produces (its own text, attribute or count change), and expect an intermittent failure from a wait that
  the previous state can satisfy.

### 2026-11-20 — A clean tree does not clear history, and a push cannot clear pull-request refs

- The private-name sweep reads only each checkout's index, so it passed on trees while the same names sat in hundreds of
  earlier commits. After the history was rewritten and force-pushed, GitHub still served the old commits through hidden
  `refs/pull/*` refs, which only Support can remove. Scrub a name before the first commit of a pull request that mentions it,
  scan history (`git log --all -S<name> -i`, plus messages and paths) when auditing, and treat a leak that reached a merged
  pull request as needing a Support request, not only a rewrite.

### 2026-11-20 — Rewriting public history: back up, toggle protections, and expect the clone to lose its wiring

- Sequence that worked: mirror-clone and back up first; run `git filter-repo --replace-text` and `--replace-message` with the
  same expressions on a mirror (delete `refs/pull/*` locally first); confirm every `main` tree is byte-identical to before;
  turn off the branch ruleset and set classic branch protection to allow force pushes (both guard `main`, so one is not enough),
  push heads and tags only, then restore both from saved copies. Run the same filter in each working checkout so commit IDs
  match, answering `N` when it asks to continue a run older than a day.
- `filter-repo` removes `origin`, drops branch upstream settings and resets the working tree, so save uncommitted changes as
  a patch (`git diff HEAD --binary`) and the per-branch config first, re-add the remote and reapply both afterwards.

### 2026-11-20 — Tell tools their budget through a generic variable, and keep private names out of every spelling

- Public tooling should size its worker pool from a neutral variable (`PORTFOLIO_CPU_CORES`) that the scheduler sets, never from
  anything that names the scheduler. The same rule covers environment variable names, default paths and image tags: put the
  location in a gitignored local config or an environment variable, and use generic wording in comments and tests. A common-word
  repository name still trips the sweep as a path segment (for example, a Gmail label `<category>/...`); read such a default from the code
  instead of restating it in a test.

- **Hand the user one script for a multi-step rework, not a list of commands.** A K3s change (install a config, restart the service, confirm encryption, read the kubeconfig, apply RBAC) was handed over as nine separate commands. Pasting them one by one surfaced the failure late: the unit file passed `--write-kubeconfig-mode=600` on the command line, which overrides `config.yaml`, so `kubectl` still failed after the restart that was meant to fix it. A script would have checked `systemctl cat` for the flag before installing anything, backed up what it replaced, verified the final mode, and exited non-zero on that mismatch. Write it with `set -euo pipefail`, `--dry-run`, preconditions first, `/usr/bin/sudo` per step, and a verified end state, then give the user one `/usr/bin/bash <absolute path>` line. The rule is in the Sudo Boundary section of `AGENTS.md`. Also check where a setting can be overridden (command-line flags, drop-ins, environment files) before telling the user that editing one file will change it.

- **A recovery UI cannot bootstrap from the vault it exists to unlock.** A PIN gate could validate from a TPM-sealed
  fingerprint key after reboot, but the credential UI still fetched its own login token from the locked daemon and
  restart-looped. Seal only a narrow UI token separately, deliver it through a systemd credential, keep the vault
  password interactive, and fail closed when the configured credential is missing or empty.

### 2026-11-29 — A known environment gap belongs in the operating rules, not only in lessons

- Several lessons already recorded that agent shells lack the user bus, yet agents kept handing the user bare `systemctl --user` commands that failed. When a lesson changes how every command must be written, state it as a rule in `AGENTS.md` and the AGENTS template (see User-Scope systemd Commands).

### 2026-11-29 — Strip Git's hook variables before running Git against another repository

- Hooks export `GIT_DIR` (and often `GIT_INDEX_FILE`), which `git -C <dir>` does not override. A test that built a
  temporary repository, run by a pre-push hook, set `core.bare=true` on the real one and replaced its index. Remove
  those variables in the test setup and in any tool that clones or checks out elsewhere.

### 2026-11-30 — A hand-off rule must reach the instruction files agents load

- The absolute-path and one-script hand-off rules were added to the control plane and the new-repo
  template only. A child-repository session loaded the workspace, category and repository files,
  which asked only for the exact command, and one of them showed relative `sudo` examples, so the
  agent handed over relative commands. When a rule changes how commands are written, also add it to
  the workspace and category `AGENTS.md` (and their separate `CLAUDE.md` copies) and fix the
  examples in repository files.

### 2026-11-30 — Stacked start conditions: the cruder one decides

- Two `ExecCondition=` guards run in order, so the older one-heavy-job-at-a-time rule deferred jobs before the resource arbiter's budget queue ever saw them, retrying blindly while a long job ran. Find which guard wrote the deferral before tuning either, and give any rule that defers a way to count the wait and yield to it.

### 2026-12-03 — Mutation latency ends when the new state is visible

- An HTTP mutation can reply quickly while the UI still waits on a global refresh, aggregation, or polling loop. Benchmark
  from dispatch through the canonical read model, keep response time as a diagnostic sub-measure, and require a unique
  per-sample nonce so the previous state cannot satisfy the wait. Repeated probes belong on isolated synthetic state;
  owner data, irreversible actions, and external side effects are outside the benchmark target.

### 2026-12-23 — Unattended follow-ups must outlive the pull request they follow

- Pull requests here often merge within minutes, so a job that acts only on open ones silently does nothing. Give it a path for merged ones, and do not spend a retry on a run that would only defer.
- In a fork checkout `gh pr create` and `gh pr list` can resolve to the upstream project. Automation names the repository with `-R`, and a failed step is retried rather than recorded once.
- An unattended job that skips its whole run and exits 0 looks healthy for months. Narrow a skip to what is actually unsafe (the dirty repository, not the portfolio), and check that a job's last real run is recent, not only its last exit status.

### 2026-12-23 — What the launchd runner imports must load on Apple's Python

- `run_traction_control_job.sh` runs `/usr/bin/python3`, which on macOS is older than the tests' interpreter and has no
  `tomllib`. A new import there, or in anything it imports, needs a guard: a fail-open inside the program cannot catch a
  failed module-level import.

### 2026-12-23 — A test or unit file must not assume the host it lands on

- A test that loads a tmux configuration on the default socket rewrites the options of the user's live server. Tests
  start their own server with a private socket (`tmux -L <name>`) and stop it afterwards.
- A manifest that writes `%h/git/...` installs a unit that cannot start on a host whose checkouts live elsewhere, and
  `systemctl enable` still succeeds. After installing a unit, run it once and read its result.

- When a scheduled review can defer after admission, include those recorded outcomes in scheduling priority. Clearing the guard state at service start can otherwise erase credit before the review checks its checkout.
