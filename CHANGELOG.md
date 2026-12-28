# Changelog

All notable changes to `traction-control` are documented here.

## Unreleased

- The shared content width in the system theme guide is now 90rem on desktop (was 70rem).
- The system theme guide requires pages under the top bar to give text boxes and tables one shared width,
  70rem on every page.
- The bug sweep never publishes security findings for a repository that is not verified private: they stay in an
  owner-only local report.
- launchd jobs now get the job guard: deferral when the Mac is busy or thermally throttled, one heavy job at a
  time, and a time limit (untested on a real Mac).
- The daily audit now reports a `repository.toml` with no topics and a local code of conduct that is not the
  Contributor Covenant 3.0 (`scripts/check_community_standards.py`).
- CI discovery now scans edited checkouts, tells a run that never got a runner from a failing job, and a default
  branch red for 3 days is reported by the job-guard notifier.
- The bug sweep lands its `BACKLOG.md` findings through a branch and pull request instead of leaving checkouts
  dirty.
- Scheduled agent jobs record whether each run did real work; a job deferred or skipped for 7 days is reported
  by the job-guard notifier. The Codecov repair no longer waits for an idle control-plane checkout, and a new
  worktree no longer counts as busy.
- Add a daily runner access token expiry check (`scripts/runner_token_expiry.py`) that alerts 14 days ahead and
  when GitHub rejects the token. Install with `scripts/install_runner_token_expiry.sh`.
- Runner failover no longer moves a repository to a pool that cannot take work, returns one stranded there to
  hosted, and alerts when no pool works (`scripts/owner_alert.py`). Re-run `scripts/install_runner_failover.sh`
  for the alert targets.
- Dataset backups no longer report success when a directory cannot be listed or a file cannot be read: both
  engines fail the run, and a partial copy never replaces a complete one.
- K3s image refresh retries `verify.sh` for about a minute after a rollout before rolling back: a service can
  refuse connections for a few seconds after `rollout status` succeeds.
- The shared top bar fits any number of items on a phone, with each icon above its label, so Clockwork's new
  Pins menu is not wrapped or cut off.

- Fix the template consolidation job, which skipped the whole run whenever any repository had uncommitted policy
  files or was in use: those repositories are now off limits and the rest are reviewed.
- Clean up stale branches: the weekly purge now also deletes finished branches on origin, a merged pull request only
  counts when it accounts for every commit on the branch, `gh` is asked about the repository itself on fork checkouts,
  and a weekly agent (`scripts/branch_review_agentic.sh`) settles what the purge cannot, after bundling each branch.
  `repo_settings.py` turns on delete-branch-on-merge.
- Runner failover no longer blames the previous pool's runs on the new one, re-runs a cancelled run only once it has
  finished (retrying a refused re-run), and records each move as it happens, so a `gh` timeout cannot strand a
  repository on a fallback pool.
- Repo mail delivers a file re-sent to a second repository, and `send` refuses names the router never picks up.
- Codecov coverage repair now also handles pull requests that merged before it could reach them: a few at a time, it adds
  the tests in a new pull request. The monitor names the repository when opening its backlog pull request, which failed
  silently on fork checkouts, and retries a failed one.
- Keep private-repository CI on GitHub-hosted runners by default and fail it over `hosted -> azure -> local` when runs are
  stuck or refused (`scripts/runner_failover.py`, five-minute user timer), restoring hosted after a cooldown. The Azure power timer
  now only counts repositories that point at Azure, so a hosted queue no longer starts the VM.
- The shared portfolio top bar supports six compact mobile navigation items, allowing service owners to split an
  overgrown Services dropdown into focused System, Operations, and Apps menus without wrapping the bar.
- Require every new or materially changed web mutation to carry end-to-end visible-state p50/p95 benchmark evidence by
  default. The portfolio rule and new-repository template define a nonce-verified synthetic safety contract and point to
  Tachometer's mutation benchmark instead of timing HTTP replies or repeatedly changing owner data.

- Encrypt repo mail archives with age and keep a second, byte-identical copy on another filesystem. Both copies are verified before anything is removed, nothing expires while either folder or the keys are unusable, a missing backup copy is remade, and `repo_mail.py archive list|verify|restore` reads them back. The daily audit reports missing or mismatched copies.
- Add repo mail (`scripts/repo_mail.py`, `docs/repo-mail.md`): a self-ignoring `.inbox/` and `.outbox/` in every repository, a routing agent that delivers drop-folder and outbox material, an inbox agent per repository that drafts consolidated backlog items for review in To Code (written to `BACKLOG.md` only once approved), and expiry that archives and verifies each finished delivery before removing it. Source files are held until the backlog item they led to is checked off. Runs on a user timer with host-local models; the daily audit reports overdue reviews and stuck or unremovable deliveries. Mailboxes are excluded from the local-configuration backup and from K3s image build contexts.
- Pull-request AI attribution is checked in CI. `dot-github` ships `attribution-check.yml` and `scripts/check_ai_attribution.sh`, using the same names and four patterns as `scripts/git-hooks/commit-msg`. The caller template is `docs/templates/attribution-check.yml`. Merge the workflow repository before the caller repositories: callers pin `@main`.
- The job guard gives waiting jobs priority: a heavy job deferred twice (`priority_after_deferrals`) stops waiting for other heavy jobs and lets the resource arbiter's budget admit it. Deferred four times (`hold_others_after_deferrals`), it makes other heavy jobs that have not started wait for it and retries every 10 minutes. Running jobs are never interrupted, the count survives a dropped trigger, and heat and load limits still apply.
- The daily K3s image refresh now covers the CI runner image: its recipe is `deploy/k3s/build-image.sh`, builds upgrade the base image's packages without a layer cache, and a check pod proves the CI tools run before and after promotion. The refresh also handles images with no application files, interpreters without pip, and a base image version set by `ARG`.
- Tracked files write the repository root as `<repo>` in hand-off commands, while the command given to the user carries the real path (AGENTS.md and the AGENTS template).
- Fix the restic backup pruning history after an incomplete snapshot: when restic cannot read every file, the snapshot is tagged `incomplete`, the run exits 1 and skips retention, `status` does not count it, and a later `forget` never keeps it in place of a complete one. A run limited to named datasets now applies retention to those only.
- The K3s image refresh writes each result to the journal as it happens, not when the whole run ends.
- The K3s image refresh also upgrades pip itself when a recipe leaves it behind, `--force` now rebuilds for updates a previous rebuild could not apply, and the timer template's install steps keep the manifest outside the repository and name the limits and timeout the job needs.
- Make the daily bug sweep record every confirmed finding in the affected repository's canonical `BACKLOG.md`, deduplicating existing work and keeping speculative review notes out. The wrapper now rejects custom prompts that omit the versioned backlog-capture contract.

- Fix the weekly repository description sync reporting nearly every repository's `.github/repository.toml` as missing: it read the file with a POST, because `gh api` switches method when a field is given. It now forces GET.

- Add `scripts/k3s_image_refresh.py` and its daily Clockwork timer template: the portfolio's own K3s images are rebuilt when a base image, OS package or Python package moves, from the application code already deployed, verified, rolled out, and rolled back if verification fails. See `docs/auto-upgrades.md`.

- Agents must always give `systemctl --user` and `systemd-run --user` commands with `XDG_RUNTIME_DIR` set inline (AGENTS.md and the AGENTS template).
- The weekly repository description sync also applies topics from each repository's merged `.github/repository.toml` when GitHub's list differs. It still fills only an empty description, and it does not invent a topic list, change branch rules, or unarchive a repository.
- Run `scripts/resource_limits.py check --no-journal` from `scripts/portfolio-audit.sh`. An unapproved raise, a missing baseline, or an edited audit log fails the audit; warning lines are shown and do not. The user-journal peak scan stays on a weekly timer, `resource-limits-observe-weekly`, installed by `scripts/install_resource_limits_observe_systemd.sh`. The timer prints peaks and then runs `check`, and it does not raise a limit.
- `check_ci_python_versions.py` now also flags a literal `matrix: python-version: [...]` list (it only saw `python-versions:`), and reports CI Python versions or a `requires-python` floor below the floor of a sibling `casonk/<pkg>` the repo installs (e.g. dyno-lab, >=3.11). `--strict` makes it usable as a pre-commit hook; this is how one repository stayed pinned to 3.10 and failed every CI run.
- Add `scripts/azure_runner_power.py` and its Clockwork timer (`scripts/install_azure_runner_power.sh`): start the Azure runner VM when CI is waiting for it and deallocate it after 20 idle minutes, so the free-credit subscription only pays while CI runs.
- Sudo hand-offs must use absolute paths for the executable and every file, including `/usr/bin/sudo`, so the command pastes from any directory (AGENTS.md and the AGENTS template).
- Add the "stay current automatically" standard (`docs/auto-upgrades.md`): CI Python matrices use `python-versions: auto` / `auto-edges` resolved centrally by `dot-github`, container and Playwright/Node currency is owned by `windshield`, host packages by `fedora-debugg`. `scripts/check_ci_python_versions.py` reports repositories with a hard-coded Python list or an end-of-life `requires-python` floor, and `portfolio-audit.sh` surfaces both as warnings.
- Add `scripts/resource_limits.py`: explicit CPU and memory limits for every scheduled job, derived from the per-run peaks systemd logs
  in the user journal, and a regulated way to raise them. `baseline` proposes limits from history, `raise` needs a reason and
  evidence and writes a hash-chained audit log before changing the registry, `check` fails on a value above its last approved one or
  on an edited log, and `observe`/`history` show the evidence. The registry and log name real jobs, so they stay in ignored
  `config/resource-limits/*.local.*` files; a synthetic example and `docs/resource-limits.md` are tracked.
- Register the File Browser pod (`10.43.0.64:8080`) and its host address in the deployment-modes address table.
- Add a restic engine for the ignored datasets (`scripts/state_restic_backup.py`): deduplicated, client-side encrypted and
  compressed backups on the spinning disk with 7 daily / 5 weekly / 12 monthly / 3 yearly retention, SQLite staged through its
  backup API, a restore drill and a read-back check. Its password file is separate from the age keys. A third daily timer runs it,
  and the audit reports a missing or stale restic backup. The age-and-zstd engine keeps running alongside it.
- Add `scripts/age_key_helper.sh` (`recovery-key`, `protect FILE`): passphrase-protect an age identity or create a recovery key
  pair on a spinning disk without printing the secret, and `check_bulk_storage.py --kind PATH`. Document the current rotation and
  compression policy in `docs/local-state-backup.md`.
- Back up local-only state on a schedule (docs/local-state-backup.md, Agent Operating Rule 19). `scripts/local_state_bundle.py`
  discovers every Git-ignored local config file, the SSH and GPG keys, the clockwork certificate authority and Terraform state,
  writes one deterministic archive, and has the private encrypted-config store encrypt it and push it to a private `local-state-backups` branch.
  `scripts/state_dataset_backup.py` writes age-encrypted, checksummed, versioned generations of large ignored datasets to a
  spinning disk (SQLite copied through its backup API, each generation decrypted and read back before it counts, oldest pruned
  after a verified run) and refuses a flash or in-repository destination. `scripts/install_local_state_backup_systemd.sh`
  installs the two daily timers, and `portfolio-audit.sh` fails when either backup is stale or unverified. The private sidecar is
  not used: it accepts only public-registry repositories and SFTP targets.
- Run every standalone unittest module from pre-commit (and so from CI, which runs pre-commit): the Codecov monitor, runner pool,
  Azure scale-set installer, Azure Windows runner stack, Windows runner broker (Go; skipped without Go), premium Linux class, Linux
  image bake, image backup and bulk-storage checks were listed in `AGENTS.md` but ran only by hand. Add
  `tests/test_audit_bulk_storage.py`, which runs the whole portfolio audit against a fake portfolio and fake disks and checks that
  a bulk path on flash is counted and fails the audit, and that one on a spinning disk does not.
- Make "bulk data goes on a spinning disk" a portfolio standard: `docs/bulk-storage.md` and Agent Operating Rule 18, plus
  `scripts/check_bulk_storage.py`, which the portfolio audit runs. It reads local env files for bulk-suffixed paths
  (`_DOWNLOAD_DIR`, `_BACKUP_DIR` ...) and the ignored `config/bulk-storage.local.toml`, and reports any on flash or on an
  unidentifiable disk (fail closed). `config/bulk-storage.toml.example` is the synthetic template.
- Keep bulk golden-image backups on a spinning disk: they now live in `/mnt/16tb-sata/portfolio-backups/runner-images/` (the old
  path is a symlink), and `backup_azure_runner_images.sh` refuses a destination whose physical disk is not rotational (through
  symlinks and the encryption layer; unknown counts as flash) unless `--allow-flash` is given. The first backup run had written
  its raw disks to NVMe before this was caught.
- Keep golden-image backups out of Git on two more layers: `.gitignore` now covers `*.vhd`, `*.vhdx`, `*.vhd.zst`, `*.vhd.partial`, `*.qcow2`
  and `runner-images/`, and `backup_azure_runner_images.sh` refuses a `--dest` inside any Git working tree. They already
  lived outside every repository by default.
- Add `scripts/backup_azure_runner_images.sh`: a local, verified backup of the Windows and Linux golden images (temporary disk,
  never-printed download link, size and VHD-footer checks, SHA-256, zstd, a decompress-and-rehash proof, then link revoked and disk
  deleted) into the owner-only `~/.local/share/portfolio-backups/runner-images/`. Restore is documented and marked not yet
  exercised.
- Pin Git for Windows in the Windows bake by release tag (`GIT_TAG`, default the version in the current image) and fail if the
  installed version differs; both bakes now save a manifest of what they installed, and the Linux image carries
  `/opt/runner-image-manifest.txt`.
- Build the premium Linux golden image: `scripts/bake_azure_linux_image.sh` and `config/github-runners/linux-vm/bake-image.sh`
  create a template VM, install the tools, a `runner` user and the digest-verified Actions runner, capture a `linux-runner`
  image version and delete the VM, then verify the image by booting a throwaway VM with the broker's own cloud-init script
  (`--verify-only` re-runs that). The definition is Trusted Launch (Azure's rule for a Trusted Launch template VM), and the
  broker's Linux VM definition now requests Trusted Launch with Secure Boot and vTPM. The broker's Linux class stays off and
  undeployed.
- Flip two Terraform defaults in the Windows stack: `enable_template_vm` is now `false`, so a plain `apply` cannot recreate
  a billing template VM (rebake with `TF_VAR_enable_template_vm=true`); `enable_linux_image_definition` is now `true`
  because a Linux image version lives in it. The Windows bake script now checks that the template VM exists and says how
  to create it.
- Add an optional, **off-by-default premium class to the Windows runner broker**: one disposable Linux VM per job
  (`<repo>-linux-vm`), for deployments that need root, Docker, systemd or a VM boundary on Linux. A class is threaded
  through the fleet, scaler, reaper, VM definition (Linux image and size, cloud-init user data with a base64-only guard
  on the runner configuration, a `class` tag) and `main`; both classes share the one cap. Enabled only by
  `WIN_BROKER_LINUX_VM=1` plus a Linux image id, by `install_azure_win_broker.sh --with-linux-vm`, and an optional empty
  `linux-runner` image definition (`enable_linux_image_definition`). Not deployed or exercised against Azure: the
  runbook documents the trade-offs (2 to 3 minute start, 5 to 10 times slower for typical jobs) and the image contract.
- Add the Windows runner broker (`services/win-broker`, Go): a Linux pod that registers a runner scale set per allowlisted
  private repository through GitHub's `actions/scaleset` client, creates one fresh Windows VM per job from a golden image
  with a single-use runner configuration, and deletes it afterwards, with a global cap, a reaper that enforces a time limit,
  a dry-run mode and its own network policy and managed identity. Includes the image bake
  (`scripts/bake_azure_windows_image.sh`, `config/github-runners/windows/`), the installer
  (`scripts/install_azure_win_broker.sh`), a compute gallery in the Windows Terraform stack with an optional template VM,
  and `runner_pool.py windows set|clear|status` (the `CI_RUNS_ON_WINDOWS` variable that `casonk/.github` `install-check`
  now reads). Tested live: the `install-check` Windows legs passed on broker VMs and no VM was left behind.
- Record the live test of the Azure Windows runner VM (reachability, tools, closed inbound, the one-time `Microsoft.DevTestLab` registration the auto-shutdown needs) and propose a Linux broker that creates a fresh Windows VM per job from a golden image and deletes it, using GitHub's `actions/scaleset` client and just-in-time runner configs.
- Add the Azure Windows runner stack: `scripts/azure_windows_runner_stack.sh` and `infra/azure-windows-runner/terraform`
  (separate resource group and state from the Linux pool, Windows Server 2022, no inbound port, generated password kept
  only in the local state, daily auto-shutdown). It has been planned against Azure (10 resources) and not applied; the
  runner registration is still to be built.
- Add `scripts/runner_pool.py`, which shows and switches the self-hosted runner pool (`local`, `azure`, `hosted`) of each
  private repository through its `CI_RUNS_ON` variable, with `balance`, a dry run, and a refusal to point a repository
  at Azure before its scale set is recorded.
- Add `scripts/install_azure_runner_scale_sets.sh`, which installs one `<repo>-azure` scale set per private repository
  on the Azure runner VM and builds the runner image there (no SSH streaming). `--dry-run` and `--print-script` run
  offline. The runbook gains the rebuild order, the pool commands, the `install-check` behaviour and the macOS and
  Windows research (Azure has no macOS VMs; a Windows VM costs $0.0468 an hour).
- Add `scripts/monitor_codecov_emails.py`, a read-only Gmail monitor for Codecov patch-coverage comments. For a
  comment that reports missing coverage it opens a backlog pull request (`[codecov:DATE]` item in the repository's
  `BACKLOG.md`) and, for an open pull request, schedules `scripts/codecov_repair_agentic.sh`, an unattended agent
  (`config/prompts/codecov-repair-agentic.md`) that adds tests on the pull request branch, at most twice per pull
  request. It sends no notification of its own. Includes a Clockwork job template and
  `scripts/install_codecov_email_monitor_systemd.sh`.
- Add `scripts/scaffold_deployment_modes.py`, which generates the deployment-modes contract into a repository for one
  of four kinds (`job`, `worker`, `service`, `sandbox`): `deploy/deploy.sh`, the generic `deploy/k3s/` helpers, the
  example config, docs, a README section, a `.gitignore` rule, and a full `tests/test_deploy_modes.py` that passes from
  the first run. App-specific steps (`apply.sh`, `verify.sh`, the Containerfile, manifests) are stubs that fail loudly.
  It refuses addresses and ports already in the doc's table and refuses to overwrite without `--force`.
- Add `scripts/check_deployment_modes.py`, a static conformance checker for any repository (selection order, `set -E`,
  config reads, hand-over order by kind, executable scripts, gitignore, docs, tests, manifests). Both are covered by a
  pre-commit hook that round-trips every kind: scaffold, run the generated tests, run the checker.

- Extend `docs/deployment-modes.md` with the intake extractor sandbox (a variant that sandboxes one function and
  switches the service over with a systemd drop-in), the shock-relay digest sender as a reference, the new
  address `10.43.0.61:5455`, the `set -E` rule for restore traps, and two more required tests (every deploy script
  is executable; a failure inside a function still restores). Add four lessons from these rollouts.

- Add `docs/deployment-modes.md`, the contract for services that run `dev`, `host` or `k3s` from one
  `deploy/deploy.sh` setting (K3s optional, selection order, exit codes, safe hand-over for services, workers and
  periodic jobs, the tests every implementation carries), the K3s platform conventions, and the table of
  addresses and ports in use. Add the cross-repo lessons from the first three rollouts (a private web app, the crew-chief
  listener and a private periodic job) to `LESSONSLEARNED.md`.

- Add `scripts/azure_runner_stack.sh` so the Azure runner pilot is created and
  deleted with Terraform. `plan`, `apply`, and `destroy` use the active Azure
  CLI login. State stays in the owner-only XDG state directory. `apply` refuses
  a plan that would replace a resource unless `AZURE_RUNNER_ALLOW_REPLACE=1`,
  and a failed `adopt` restores the previous local state. `destroy` deletes
  the resource group, including the disk and public IP.

- Add the Python logging convention (`docs/python-logging.md`, summarised in `AGENTS.md`): stdlib `logging` configured once at the entry point, stderr/journal output in one format, `--log-level` and `<REPO>_LOG_LEVEL`, `SyslogIdentifier` per repo, redaction before emission, and a warning for every swallowed exception. `session-control` is the reference implementation.

- Add a `commit-msg` hook to the portfolio git hooks that refuses commit messages attributing work to an AI model or tool: AI co-author trailers, session trailers, "generated with" footers and hosted session links. It enforces rule 13 from any tool. Human co-authors are unaffected, the hook chains to a repo's own `commit-msg` hook, and `install_main_branch_guard.sh` now installs it. Re-run the installer on each machine to pick it up.

- Let the global theme writer find the portfolio root without relying on its own location: `PORTFOLIO_ROOT`, else the nearest ancestor holding `util-repos/wiring-harness`, else the usual depth. A copy of the script kept outside the portfolio (to run `main` while the live checkout is on another branch) now still reads the wiring-harness registry for its allowed hosts.

- Fix `scripts/portfolio_theme_writer.py` failing to start (`ModuleNotFoundError: portfolio_site`) when run as a program: it now puts `themes/` on its import path, and a test runs it as a subprocess from another directory.

- Add a shared DNS-rebinding guard to the portfolio site seam (`host_allowed`, `Site.host_allowed`, `store_hostnames`, `registry_hostnames`) and use it in the global theme writer, which now refuses any `Host` that is not loopback or a registry/store site name. Enroll Clockwork in the seam so it can use the same guard. See `docs/portfolio-sites.md`.

- Add `scripts/rotate_azure_runner_secret.sh` to replace the encrypted ARC
  runner credential from an owner-only local PAT or GitHub App key over
  verified, temporary SSH; the helper restricts its inbound rule to the
  operator's current IPv4 and restores deny-all ingress on exit. ARC can mint
  short-lived installation tokens when configured with GitHub App credentials.
- Add generated README badges. `scripts/readme_badges.py` (`render`, `check`, `apply`) keeps a block between markers under each README's title: GitHub's CI badge when `ci.yml` exists, a static license badge from the SPDX id GitHub detects, a static Python badge from `requires-python`, and Codecov coverage where `ci.yml` turns it on (a private repository's coverage badge carries Codecov's badge-only graph token, fetched with the vault PAT). A repository only gets a badge it can show, archived repositories are skipped, and the daily audit reports any block that has drifted. See `docs/readme-badges.md`.
- Add Codecov support. `scripts/codecov_secrets.py` (`status`, `push`) reads a Codecov user API token (PAT) from the auto-pass vault (`infra` vault, `codecov/codecov-pat-user`, through the provisioning daemon), fetches each repository's upload token from Codecov's API (`GET /repos/NAME/config/`) and sets its `CODECOV_TOKEN` GitHub secret over standard input, so neither token is in any argument list or message and no upload token is stored; `docs/codecov.md` covers the account, the vault entry, the opt-in `coverage: true` in the shared Python CI workflow, and the OIDC alternative that needs no stored token. Repository names are never listed in tracked files.
- Add `scripts/actions_switch.py` (`status`, `enable`, `disable`, `usage`, `check`) to turn GitHub Actions on or off for every registry repository, also re-enabling workflows GitHub put in `disabled_inactivity`. `disable` records why; `check --notify` (daily timer in `config/clockwork/actions-switch-check.toml.template`) reports a pause left in force after the month rolls over, Actions off with no recorded reason, stuck workflows, private-repository minutes near the plan limit (weighted by runner type, public repositories excluded) and any real charge through shock-relay. See `docs/actions-switch.md`.
- Add a global theme. A page now picks `?theme=`, then its site's own choice, then the global theme, then the system. The top bar's theme menu has **This site** and **Everywhere**, plus "Follow the global theme"; Everywhere posts to `/_portfolio/global`, answered by the new `scripts/portfolio_theme_writer.py` (127.0.0.1, custom-header and same-origin checks) and stored as `[global] theme` in the owner-only local layer, rendered into `theme.js` and `chrome.js`. `portfolio_themes.py set-global NAME|none` does the same from a terminal and `show --json` returns `global`. A site with no ingress route keeps the choice for itself.
- A theme or library name that is refused now says why: it must start with a lowercase letter, then lowercase letters, digits and `-`, at most 24 characters for a theme and 32 for a library entry (the message used to omit the leading letter and the length).
- The font and the page scale each have their own rotator, on the same pattern as the theme rotator: the button steps to the next choice, and the menu beside it lists that choice only.
- Add a global colour and icon library (`themes/library.toml`: 72 colours in twelve hue families and a neutral ramp, 131 emoji in groups) and return it from `portfolio_themes.py show --json` as `library`, so an editor can offer pickers instead of empty lists. Validated on load (slug names, `#rrggbb`, non-ASCII icons up to 8 characters, unique names, safe group names).
- The shared size is a page scale: tiny, small, medium, or large (80%, 90%, 100%, 125%). It zooms the whole page, so text that sets its own pixel size scales with the headings. Medium is the current page. The Aa control and `[type].size` use these names.
- Add a shared font and base size (`[type]` in `themes/themes.toml`: system, serif or mono, and 14, 16, 18 or 20). Pages use `var(--font)`, `var(--font-size)` and `var(--mono)`. The browser switcher (`data-type-menu`, `data-type-cycle`) overrides them per site; the local theme layer's `[type]` changes the shared default.
- The local layer takes `[labels."<id>"]` tables: a new name and/or icon for a Clockwork page (by path), a registry service (by name) or a top-bar item (`nav:lists`). Validated like theme labels, rendered to `themes/rendered/labels.json` (owner-only) and returned by `show --json` and accepted by `apply`; `reset` removes it.
- `portfolio_themes.py show --json` reports each tracked theme's tracked values (`tracked`) beside the merged ones, so an editor can offer "revert to the tracked theme".
- Add an owner-only layer for your own themes: `scripts/portfolio_themes.py` reads `~/.config/traction-control/themes.local.toml` (0600, never committed), validates it (names, colours, text and icons, because the values reach CSS and HTML), merges it over `themes/themes.toml` (overrides of tracked themes, themes of your own, which themes are active, saved colours and emoji) and renders the result once into `~/.config/traction-control/themes/rendered/` (0700). The store's `_shared` theme files become relative symlinks to that render instead of copies, and `portfolio_sites.py publish` and `check` keep them. The tracked `themes/portfolio-theme.*` files and every repository's vendored fallback are unchanged. See `docs/system-theme.md`. `render_portfolio_theme.py` gains a reusable `validate`.
- Add portfolio sites: a standard-library seam (`themes/portfolio_site.py`) that lets any repository serve
  `/_portfolio/*` itself, and `scripts/portfolio_sites.py` (`list`, `publish`, `link`, `vendor`, `check`) with
  a central owner-only store under `~/.config/traction-control/sites`, one `.portfolio` symlink per checkout,
  slug fallback, a tracked public `config/portfolio-sites/sites.conf` and a verified, fail-closed private
  overlay. `install_traction_control_agents.sh --link-sites` runs it at any profile. See
  `docs/portfolio-sites.md`.

- Add the **Hulk** (purple and green) and **Neon** themes, each with a stripe under the top bar.

- Add two themes, **High contrast white** (`contrast-light`) and **Liberty** (red, white and
  blue, with a stripe under the top bar); rename `contrast` to `contrast-dark` (High contrast
  dark), keeping the old name as an alias. The top bar's theme control keeps its rotator
  button and gains a drop-down menu of every theme.

- Document how a service follows the theme (`/_portfolio/theme.css` and `theme.js`, and a
  role-to-token mapping) in `docs/system-theme.md`.

- Place the shared top bar outside `<body>` so a page that narrows its body no longer narrows the bar.

- Isolate the shared top bar from host-page CSS (`all: revert`), so a page that styles every
  `button` or `a` no longer distorts it.

- Add the shared portfolio top bar: `themes/portfolio-chrome.js` (theme, rotator and a
  navigation bar built from `/_portfolio/nav.json`, with tokens scoped to the bar) and its
  sources `themes/topbar.{css,js}`, so services behind the shared Caddy get the bar with one
  script tag. See `docs/system-theme.md`.

- Add system themes: `themes/themes.toml` defines Midnight, Daylight, Ember and High
  contrast as CSS tokens; `scripts/render_portfolio_theme.py` renders
  `themes/portfolio-theme.{css,js}` (tokens, system-preference default, saved choice,
  `?theme=`, switcher) and installs them into a consuming repo. Contrast pairs are
  tested. See `docs/system-theme.md`.

- Add `scripts/job_guard_notify.py`: one Signal, Telegram and Gmail message when the
  job guard drops a job after its deferral cap or jobs keep deferring for two hours,
  de-duplicated across jobs and over time. The guard records `dropped` events; the
  notifier is exempt from guarding. Clockwork template `job-guard-notify`.

- Add a repo-root `conftest.py` that moves pytest temp files to a private directory
  under the user cache when `/tmp` is the default, so a bare `pytest tests` no longer
  fails 79 sidecar and quadlet tests.

- Keep the repository-visibility CI test tree under the user cache (0700) instead of
  `/tmp`: the sidecar and quadlet checks refuse a working directory with a
  group- or world-writable ancestor, so 74 tests failed on any machine whose
  default temp directory is `/tmp`.

- Make the `ci-repair-agentic` and `tachometer-disk-pressure-agentic` prompts work
  in a worktree on a branch and open a pull request instead of pushing the default
  branch, which the main-branch guard refuses.

- Add an "open pull requests" phase to `portfolio-audit.sh`: a PR the account
  authored that has been open for more than `STALE_PR_DAYS` (default 3) days is a
  gap, so generated diagram and REFS PRs cannot pile up unmerged again.

- Add a "checkout currency" phase to `portfolio-audit.sh`: a checkout on its
  default branch that is behind origin, or on a work branch holding commits that
  are on no remote, is a gap. The REFS audit prompt now edits in a worktree and
  no longer leaves checkouts on local-only branches, which had stranded work in
  nineteen repositories.

- Add `scripts/check_repo_description.py` and a "repository description" check to
  `portfolio-audit.sh`: an empty description, filler wording such as "Repository
  for ...", or scaffold text is a gap, and a self-named opener, template or fork
  wording, or an over-long description is an advisory warning. The weekly REFS
  audit prompt now also reports descriptions that no longer match the README or
  `AGENTS.md` scope, without editing them. Replace this repository's own stale
  description.

- Add a "vault access" phase to `portfolio-audit.sh` that calls
  `auto-pass check-access` and counts every KeePass vault the login cannot read
  or write as a gap.

- Restore `common-words.example.json` to a synthetic placeholder and add a test
  that it stays one. The real list names private repositories and belongs in the
  ignored `common-words.local.json`; the privacy hook caught the leak.

- Let `job_guard.py install` leave a unit alone that already carries the guard's
  `ExecCondition=` (as rendered by clockwork's new `start_condition`), so the
  check does not run twice.

- Make the twice-weekly Archility job render diagrams in isolated clones and
  open diagram-only pull requests for registry-verified active repositories.
  Dirty checkouts are left untouched, existing Archility PRs are not
  duplicated, and merges remain manual.

- Add local model serving governance: AGENTS.md now makes the backend and
  settings each local model is served with a reviewed, evidence-backed
  decision held in crew-chief's serving policy, and `scripts/portfolio-audit.sh`
  runs `crew-chief policy check --live` to report drift between that policy
  and the models actually pulled.

- Fix the main-branch guard printing `cd: null directory` and `this operation
  must be run in a work tree` on every push from a bare repository: it now
  locates a bare repository by its Git directory, so bare clones outside
  temporary directories are guarded and scratch ones pass silently.
- Add repository settings as code: every repository declares its GitHub
  description and main-branch policy in `.github/repository.toml` (template in
  `docs/templates/repository.toml`), and `scripts/repo_settings.py check|apply`
  reports drift and applies the merged file to GitHub. Public repositories get
  the `main-branch-guard` ruleset (pull request required, no bypass).
- Add the local main-branch guard, `scripts/install_main_branch_guard.sh`:
  global pre-commit and pre-push hooks that refuse direct commits and pushes to
  `main`/`master` unless `ALLOW_MAIN=1` or the repository opts in. AGENTS.md
  rule 17 makes branch-and-pull-request the default for agents.

- Fix `scripts/realign_rewritten_checkouts.sh` skipping every real rewritten
  clone as "diverged with local-only commits": `grep -q` under `pipefail`
  turned a found tree into SIGPIPE failure on any non-trivial history.
- Add `scripts/realign_rewritten_checkouts.sh`, which moves the other clones
  of a rewritten portfolio (the Mac's, for example) onto the new history
  without losing local work: it resets only clones whose HEAD content exists
  on the new origin branch, keeps non-colliding local changes, and keeps the
  old HEAD as a local `legacy/pre-rewrite-<date>` branch. Repositories are
  discovered, so the tracked script names none.
- Backlog items keep Git-excluded material in a local attachment folder named
  after the item; the GitHub Support purge request moved there.
- AGENTS.md rule 13 now discloses AI assistance once per repository, in a
  standard `CONTRIBUTING.md` section (`docs/templates/CONTRIBUTING-ai-disclosure.md`),
  instead of per commit; `scripts/portfolio-audit.sh` reports a local
  `CONTRIBUTING.md` without it. Per-commit AI attribution trailers were
  removed from the published history of every portfolio repository that
  carried them.
- The backlog's GitHub Support purge item now covers all three history
  rewrites (2026-10-11, 2026-10-14 and 2026-10-15).
- Agentic jobs check, before contacting any provider, that no other agent is
  working in the checkout: a `codex`, `claude` or `copilot` process whose
  working directory is inside it, or any Git-visible file edited within the
  last 15 minutes, defers the run (exit 0, logged) or marks a repository
  `busy` in the inventory. A codex session editing the control-plane checkout
  for several hours on 2026-10-14 is the case this covers.
- A `local` provider runs codex against a model served by the local Ollama
  instance. It is opt-in (`AGENTIC_LOCAL_FALLBACK=1`) and is tried after
  `codex`, `claude` and `copilot` in `auto` mode.
- Agentic jobs in `auto` provider mode now fall back to the next ready
  provider (`codex`, then `claude`, then `copilot`) when the chosen one fails
  within two minutes of starting or reports a quota or rate limit. Before, a
  provider that passed its readiness probe and then failed on the real run
  ended the job, which is how the `--full-auto` removal went unnoticed.
- Portfolio scans (archility daily and weekly, the portfolio audit, and the
  agentic jobs) now count a directory as a repository only when its `.git`
  holds a `HEAD` file. An empty `.git` at the portfolio root, left behind as a
  sandbox mount point, made every scan treat the whole portfolio as one more
  repository: archility rendered diagrams into the portfolio root and timed
  out, and the agentic jobs listed the root as a candidate.
- `repository_visibility.py audit-private-disclosures --common-words FILE`:
  private repository names that are also ordinary words can be listed in an
  ignored local file. Such a name no longer matches as a word in prose but
  still matches as a slug, a path segment, or with `.git`. Each entry needs a
  reason and must name a private repository. `portfolio-audit.sh` passes
  `config/repository-visibility/common-words.local.json` when it exists.
- The six agentic job scripts now call `codex exec --sandbox workspace-write`
  instead of `codex exec --full-auto`. Newer `codex` releases removed
  `--full-auto` from `exec`, so every run since 2026-06-20 exited 2 at
  argument parsing, before the agent started.
- `scripts/job_guard.py install` now writes the time limit that matches the
  service type: `TimeoutStartSec=` for a oneshot unit, `RuntimeMaxSec=` for any
  other. It used to write both, and systemd logged "RuntimeMaxSec= has no
  effect in combination with Type=oneshot" for every guarded unit on each
  reload.
- Added `scripts/job_guard.py` (see `docs/job-guard.md`). `install` writes a
  systemd drop-in for every timer-driven user service that adds a start
  condition and, where the unit has none, a time limit. The condition defers a
  job while the CPU or GPU is hot, load is high, or another heavy job is
  running, and retries it later a bounded number of times. Jobs can be marked
  `light` or `exempt` in an optional local config. The guard fails open: an
  unreadable sensor or a broken config never stops a job.
- `scripts/repository_visibility.py record-public-observed`: record a
  repository that is already public on GitHub but in neither half of the
  registry. Until now the only way to register one was to edit the JSON pair by
  hand, because `record-private` writes only the private half and
  `reconcile-observed` needs an existing entry. The command observes
  github.com, requires the immutable ID and canonical slug to match exactly and
  the repository to be public, refuses any ID or slug already bound, and never
  changes a repository's visibility.
- `scripts/portfolio_purge.py` can now expire backup branches. With
  `--expire-backups-after-days`, a branch under a backup prefix (`legacy/` by
  default, `--backup-prefix` to change) is deleted once it is older than that,
  even though it holds content `main` lacks; until then it is kept and the log
  says how long it has left. Age comes from a trailing `YYYYMMDD` stamp in the
  branch name, else the tip commit date. The weekly schedule enables it at 90
  days. Pre-resync safety copies were otherwise permanent: they diverge from
  `main` by design, so no content test could ever call them finished.
- `scripts/portfolio_purge.py` now reports worktree directories that git no
  longer lists — left behind under `.claude/worktrees` when a repository is
  moved — on every run, as "needs attention", stating whether each one's files
  are all ignored or already in git history. They are reported, never deleted.
  Four such directories had gone unnoticed after a repository move because no
  git command lists them.
- Tidied `BACKLOG.md`: moved five completed items out of Pending into Done,
  grouped the SSH, ttyd and router items under the previously empty Network
  Exposure Hardening heading, and narrowed the publish-workflow item to
  `sonetsim`, the only one of its eight repos not yet migrated.
- Added `scripts/portfolio_purge.py` and a weekly schedule for it
  (`config/clockwork/portfolio-purge.toml`, wrapper `scripts/portfolio-purge.sh`).
  It removes local branches that `branch_inventory` classifies as `merged` or
  `redundant`, and worktrees that are clean, unlocked, on such a branch and
  older than an age guard. Everything else is kept and listed. It is a dry run
  unless `--apply` is given; deleting merged branches on `origin` and pruning
  dangling podman layers are opt-in. The first run cleared about 140 stale
  branches and worktrees from one workstation. Recorded the accompanying
  lesson, including that `git status` rewrites the index and so must not be
  used to judge a worktree's age.
- Added an owner-only, render-only Air-primary coordinator. It validates exact
  sibling worktrees and current CLI contracts, stages deterministic private
  inputs, invokes the unchanged Clockwork launchd, Snowbridge macOS SMB-plan,
  and wiring-harness mTLS edge renderers, and records immutable generation
  manifests without activating launchd, Caddy, SMB, PF, or networking. A
  networkless, read-only Podman proof runs all three real renderers plus Caddy
  validation and covers successful and failed generation immutability plus an
  unsafe wildcard-SMB inventory refusal. A required native-SMB boolean now
  preserves that path by default while allowing an explicit local disable to
  omit only SMB prerequisites, child rendering, logs, and artifacts; the
  independent Snowbridge web role still renders when separately enabled, and
  manifests record the disabled state and reason.
- Added a three-level private-sidecar control plane: tracked public-safe code,
  explicitly selected hosted-encrypted ignored data, and strict-majority
  mesh-only ignored data with no hosted fallback. The standalone coordinator
  now bootstraps inert owner-only local config, inventories ignored candidates
  without reading their contents, archives a portable encrypted manifest with
  every Restic snapshot, and performs exact committed-snapshot restore drills
  with no-overwrite evidence bound to state, policy, targets, and repository
  identity. Hostile-tree tests and a disposable real OpenSSH/Restic Podman
  topology exercise full and degraded quorum paths while automatic failover
  remains reserved for future quorum-issued leases and fencing tokens.
- Added explicit per-target SFTP ports and a render-only Podman-on-WireGuard
  deployment slice. It bootstraps inert local config, binds one-node-at-a-time
  inactive Quadlets to the complete private target-document digest and selected
  mesh topology, and includes an owned rootless key-only SFTP image. Disposable
  Podman proofs exercise the image and the real rootless Quadlet generator. No
  coordinator unit, WireGuard provisioning, Podman socket exposure, secret
  creation, or service activation is performed.
- Added a fail-closed GitHub repository-creation wrapper that always creates
  an empty private repository, verifies `isPrivate`, and keeps source, remote,
  push, and any later public release as separate reviewed actions.
- Fixed containerized user-unit verification by giving systemd 252 a private
  ephemeral runtime directory while keeping D-Bus absent, user scope explicit,
  generators disabled, and recursive verification errors fatal. Added a fast
  source-contract regression check for that boundary.
- Added a host-safe Podman bootstrap for macOS and Linux, including rootless
  macOS machine setup, explicit connection verification, dry-run and opt-in
  smoke-test modes, plus a Podman-first engine-neutral `Containerfile` harness.
- Added isolated Linux container tests for all three bootstrap profiles using
  real local Clockwork/Archility sources, offline Git remotes, exact unit-set
  assertions, `systemd-analyze`, idempotent reruns, and safe activation refusal
  when no systemd user manager is available.
- Added `install_traction_control_agents.sh` with cumulative light, moderate,
  and heavy support-repo/job profiles, an inactive render default, a fully
  non-mutating dry run, explicit activation, provider/model configuration, and
  guarded opt-in autonomous CI repair.
- Unified macOS job identity and plist rendering with Clockwork, moved private
  environment loading into Clockwork's owner-only no-follow loader, and added
  a stateful five-minute interval poll that preserves boot-relative startup,
  bounded failure retry, successful-run intervals, and one sleep catch-up.
  Launchd activation now validates all candidates before mutation and restores
  the prior managed plist/load/disabled state on a later transition failure,
  preserving absent versus explicit disabled-override entries exactly.
- Added tracked repository and job profile data plus native macOS LaunchAgent
  rendering, launch delay/jitter adaptation, Linux `clockwork` integration, and
  a missing weekly REFS audit installer/template.
- Made the selected portfolio workloads compatible with stock macOS Bash 3.2
  and BSD command-line utilities, and staggered the overlapping architecture
  schedules.
- Added fail-closed profile reconciliation with recoverable scheduler-artifact
  archives, live-directory guards, exact Git checkout validation, and a
  secure Clockwork-owned private environment-file loader on macOS.
- Added a reversible firewalld hardening workflow that removes blanket
  high-port allowances while preserving explicit WireGuard ingress.
- Added a reversible firewalld service-zone workflow that replaces unrestricted
  trusted-zone VPN access with an explicit private-service allowlist.
- Initialized `traction-control` as the portfolio control-plane repository.
- Migrated the portfolio-wide `AGENTS.md` and `CHATHISTORY.md` from the former workspace root into this repo.
- Rolled out the portfolio baseline files across the other repositories, including governance docs, architecture blueprints, and repo-appropriate CI where needed.
- Added a local CI workflow for `traction-control` so the control-plane repo validates its own baseline.
- Standardized `LESSONSLEARNED.md` as a tracked convention across the portfolio repositories.
- Added a control-plane rule to check post-push workflow results and treat new CI failures as part of the same rollout.
- Standardized a repo-level `AGENTS.md` reference back to `traction-control` so agents can find the shared portfolio conventions from any repo.
- Documented `auto-pass`, `nordility`, and `shock-relay` as shared portfolio utilities and propagated that guidance into repo-level `AGENTS.md` files.
- Added `archility` as the shared architecture inventory utility repo and updated the control-plane/shared-utility guidance to advertise it portfolio-wide.
- Updated the control-plane guidance so `archility` is also the shared home for architecture toolchain bootstrap and render orchestration, not just architecture audits.
- Standardized the starter architecture folder layout across the portfolio around `docs/contributor-architecture-blueprint.md` plus `docs/diagrams/repo-architecture.{puml,drawio}` and documented `archility` as the generator for that layout.
- Generated the shared architecture starter layout across the portfolio, then tightened the shared render validation around exact artifact filenames after correcting `archility`'s real toolchain behavior.
- Updated the shared starter PlantUML baseline to use Smetana layout after the first render pass showed Graphviz-dependent fallback images across many repos.
- Clarified that `archility` owns two architecture-authoring paths: a deterministic programmatic starter path and a non-deterministic agentic authoring path, while also keeping Graphviz support available for richer PlantUML diagrams.
- Added `clockwork`-backed scheduler manifests and installers for the shared `archility` audit/render jobs and the daily portfolio governance audit instead of keeping tracked repo-local unit files.
- Added the portfolio-wide `BACKLOG.md`, `REFS-PUBLIC.md`, and `REFS-LOCAL.md` conventions and documented `crew-chief`, `tachometer`, `bit-byte-block`, and `wiring-harness` as shared portfolio utilities.
- Added the daily governance audit flow that checks baseline files across the portfolio and now lints `SECURITY.md` files for private-reporting, disclosure, and sensitive-content policy coverage.
- Updated the shared `archility-weekly` job to a twice-weekly `Wed,Sun` schedule and aligned the related scripts, templates, and backlog guidance with that cadence.
- Ignored repo-local `__pycache__/` artifacts in the control-plane repo.
- Added the tachometer disk-pressure agentic remediation wrapper, prompt, and `clockwork` timer installer so disk red lights route to reversible repo-local archive automation.
- Added opt-in fixed-run email notifications to the GitHub CI failure email monitor.
- Changed the GitHub CI email monitor to file failure emails into a processed folder and generated fixed notifications into a notify folder after a grace window.
- Added delayed `ci-repair-agentic.service` scheduling when the GitHub CI email monitor detects new failure emails.
