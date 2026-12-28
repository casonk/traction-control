# BACKLOG.md

Portfolio backlog for this repository. Pending items are candidates for execution —
manually or via crew-chief. Entries sourced from archility audit are tagged
`[archility:YYYY-MM-DD]`; manual entries use `[manual:YYYY-MM-DD]`.

The archility twice-weekly job populates this file automatically via `archility audit --write-backlog`.
To execute a backlog item with crew-chief: `crew-chief agent "Work on item: <item text>"`.
Mark items `[x]` when complete and move them to Done.

Material an item needs that must stay out of Git (commit IDs, drafts, backups)
lives in a local attachment folder named after the item:
`~/.local/share/portfolio-backups/backlog/<repository>/<item id>/`, owner-only,
with a `README.md` pointing back here. The item names its id as
`attachment: <item id>`; the folder itself is never committed.

## Pending

- [ ] [manual:2026-12-28] **Restore macOS checks on EC2 Mac instances.** GitHub's hosted macOS runners were often
  never assigned, so macOS is out of the reusable install check's default matrix, out of one private repository's CI,
  and Clockwork's Safari workflow is run by hand. Run these on EC2 Mac instances, then restore all three. Price this
  first: an EC2 Mac dedicated host is billed for at least 24 hours per allocation. A public repository needs ephemeral,
  isolated runners before a self-hosted Mac takes its pull requests.

- [ ] [manual:2026-12-26] **Give Clockwork's pages one content width.** Its templates set many different `max-width`
  values. Apply [One content width](docs/system-theme.md#one-content-width) and check each page at desktop and phone width.
  Done 2026-12-26: applied to its templates and merged. Done 2026-12-27: one shared variable at 90rem, live, checked
  on eight pages at desktop and phone width. Left: check the remaining pages.

- [x] [manual:2026-12-27] **Widen the other sites to the 90rem desktop width.** The guide moved from 70rem to
  [90rem](docs/system-theme.md#one-content-width). Clockwork has it; apply it to every other page served under the
  portfolio top bar and check each at desktop and phone width.
  Done 2026-12-28: merged in every repository that used the old width; layouts were not checked in a browser.

- [ ] [manual:2026-12-23] **Replace the expired self-hosted runner access token.** GitHub rejects it, so local K3s CI for
  private repositories is down. Create a fine-grained token with Administration read and write, save it to the token
  file in `docs/self-hosted-github-runners.md`, then an agent can update the runner secrets and resume the listeners.
  **Requires human:** creating the token on GitHub.

- [ ] [manual:2026-11-29] **K3s image refresh: follow-ups.** Done 2026-11-29: one image was refreshed by hand, verified on its next scheduled run, and the daily timer was installed under the job guard. A full run was watched on 2026-11-30, and the images it held for uncommitted source were redeployed from committed code and refreshed. Left: check the first unattended runs; raise the memory limit if a large rebuild stalls (that run reached the 4 GiB ceiling without a kill); cover the images it reports as unmanaged; add registry garbage collection; decide how third-party image versions are tracked.
  **Requires human:** approve and run garbage collection on the live image registry, and decide how
  third-party image versions are tracked.

- [ ] [manual:2026-12-23] **History rewrite index: what still needs rewriting, per repository.** Scanned 2026-12-23
  over published `main` and tags; other branches, `refs/pull/*` and pull-request text were not scanned.
  - AI attribution trailers added since the 2026-10-15 rewrite, public repositories (commits): archility 2,
    bit-byte-block 1, clockwork 3, crew-chief 8, fedora-debugg 12, intake 1, magneto 3, nordility 3, pit-box 1,
    portfolio-manual 1, pushshift_python 1, session-control 8, short-circuit 2, snowbridge 5, tachometer 17,
    tradility 1, traction-control 5, university-coursework 1. Four private repositories have them too.
  - Private repository names in public history: counted per repository in the local index only, because listing the
    places here would point to them. This is the inventory step of the 2026-11-29 item below.
  - Rewrite once per repository for both, then include the old commits in the GitHub Support request below. Rescan
    just before rewriting.
  **Requires human:** approve the rewrites.
  attachment: history-rewrite-index

- [ ] [manual:2026-11-29] **Ask GitHub Support to purge private repository names from public past commits.** The
  2026-11-20 item below covers only what that history rewrite left behind. A name that a later commit removed from a
  current file is still in public history. Left: inventory every public repository's file history, commit messages and
  pull-request text with the disclosure audit's name lists; rewrite the affected histories first (Support does not
  rewrite branches); then open a "Remove sensitive data from a repository" request, combined with the 2026-11-20 one if
  that is still open. Edit pull-request titles, descriptions and comments by hand.
  **Requires human:** decide on the history rewrite and submit the GitHub Support request.
  attachment: github-support-purge-later-names

- [ ] [manual:2026-11-20] **Ask GitHub Support to purge the old commits left behind by the private-name history rewrite.**
  The history of seven public repositories (clockwork, crew-chief, intake, snowbridge, terminility, tradility, wiring-harness)
  was rewritten on 2026-11-20 and branches and tags are clean, but GitHub keeps the old commits reachable through hidden
  `refs/pull/*` refs, direct commit URLs and cached views, which cannot be rewritten from a push. Open one "Remove sensitive data
  from a repository" request covering all seven (draft and the old commit IDs are in the attachment), then confirm with a fresh
  `git clone --mirror` that `refs/pull/*` no longer reaches them. Also edit or delete pull-request titles, descriptions and
  comments that name private repositories; Support cannot change those. Delete the pre-rewrite backups once confirmed.
  **Requires human:** submit the GitHub Support request and edit the pull-request text.
  attachment: github-support-purge-leaked-names
- [ ] [manual:2026-11-19] **Local-state backups: remaining steps.** Done: the daily configuration bundle (private config store,
  private `local-state-backups` branch), the encrypted dataset backups on the HDD including agent session history, their audit
  checks and the standard (`docs/local-state-backup.md`, Agent Operating Rule 19). Remaining:
  1. Done: passphrase-protected copies of the global and machine identities and a recovery key (decryption proven 2026-11-19)
     are on the HDD in `portfolio-backups/keys`, and the recovery recipient is on the global and desk layers and the age
     dataset generations. Remaining, manual (owner): copy the three `.age` files in that directory to removable media kept off
     this machine, then prove a decrypt from the removable copy; add the recovery recipient to the other machine's layer and
     re-encrypt its payloads (this host cannot decrypt them).
  2. Offsite copy of the dataset generations in the cloud. They are already client-side encrypted; choose the destination,
     bound its cost, and add the transfer as a third step after the verified local generation. Not started on purpose.
  3. restic is built and running (7 daily / 5 weekly / 12 monthly / 3 yearly) beside the age engine. Repeat the restic drill over
     a few weeks, then retire the age-and-zstd dataset generations and their timer; keep the age keys for the configuration
     bundle.
  4. Repeat the restore drill quarterly. (The unreadable root-owned config file was fixed 2026-11-19; the bundle covers it.)
  **Requires human:** copy keys to removable media, add the recovery recipient on the other machine, choose an
  offsite destination and budget, and run restic drills before retiring the age generations.
- [ ] [manual:2026-11-18] **Bulk data off flash (follow-ups to the storage survey).** Done: the standard
  (`docs/bulk-storage.md`, Agent Operating Rule 18), the audit check (`check_bulk_storage.py`), the verified HDD copy of the
  large dataset mirror (the NVMe original is kept on purpose, with a README marking the copy as removable; delete it only
  with the owner's go-ahead) and the torrent download directory moved to the HDD. Remaining: the duplicated local model
  files stay for now because the owner may benchmark again (revisit occasionally); prune about 26 GB of unused container
  images; move the small history-rewrite backups to the HDD.
  **Requires human:** approve pruning container images, moving the history-rewrite backups and deleting the
  NVMe dataset copy.

- [ ] [manual:2026-11-15] **Portfolio standards review: what is done and what is left.** A read-only audit of the 52
  repositories (33 public, 19 private; two directories that look like repositories are git worktrees of `crew-chief`
  and are not counted) found the gaps below. Done 2026-11-15: the Contributor Covenant 3.0 is the account default in
  `.github` and 42 repositories were moved onto it (generic or old-Covenant local copies removed so they inherit it;
  those with repository-specific rules keep them under the 3.0 text); `repo_settings.py` now validates, checks and
  applies `topics`, and 43 repositories have topics and corrected descriptions applied on GitHub.
  - **Held by GitHub Actions billing:** nine private repositories' pull requests (Covenant and topics) failed before any
    job started ("recent account payments have failed or your spending limit needs to be increased"). Fix the billing or
    spending limit, re-run the failed jobs, then merge them (the rollout state files record which) and run
    `repo_settings.py apply`.
  - **Licences (owner decision):** 43 MIT, 2 Apache-2.0, 1 LGPL-2.1 and 8 that GitHub reports as "other". Three public
    documentation repositories use Creative Commons, which is deliberate but should be written down as policy. Four
    **public** utility repositories (a torrent UI, a remote-access config repo, a VPN config repo and a file-sharing
    repo) carry an all-rights-reserved licence, one reading "Private - not for distribution", while the rest of the
    public portfolio is MIT. Decide each on purpose: relicense under MIT, or keep reserved and say why.
  - **Index accuracy (done 2026-11-24):** removed the two `crew-chief` worktree rows from the untracked portfolio
    `AGENTS.md` indexes (the workspace root and `util-repos/`). Those directories are gone and `crew-chief` has one
    worktree. The stated shared-utility count is 35.
  - **Smaller gaps (done 2026-11-24):** every checked-out README already has a generated badge block.
    The checkouts whose `CLAUDE.md` was a copy or absent now use a gitignored symlink to `AGENTS.md`.
    The weekly description sync applies topics from the merged settings file when GitHub's list differs.
    It still does not invent a topic list, change branch rules, or unarchive a repository.
  - **README badge refresh (done 2026-11-24):** drifted generated badge blocks were rebuilt from each
    repository's current facts and merged. One repository was left out because an open pull request
    already edits its README.
  - **Not found:** a "2.0 Contributor Covenant badge" is not in any checked-out README; locate where it is displayed.
  Done 2026-12-23: the topics and Covenant checks are `scripts/check_community_standards.py`, run by
  `portfolio-audit.sh` with the existing baseline checks; every checkout passed. The documentation licence policy is
  already in `AGENTS.md` (License guidance: `CC-BY-4.0`).
  **Requires human:** fix Actions billing if it still holds those pull requests, decide the four reserved licences,
  and say where the "2.0 Contributor Covenant badge" was seen.
- [ ] [manual:2026-11-11] **Resolve the `snowbridge` catalog path.** The `snowbridge` checkout has an
  `upstream` fork remote, and `verify_checkout` requires every remote of a checkout to be the same
  registered repository, so the checkout is unverifiable. Its catalog row therefore points at
  `github/casonk/snowbridge`, which does not exist, and a `materialize` would clone a second copy.
  `reconcile --skip-unverified-checkouts` only avoids the error. Choose: remove the `upstream` remote from
  the checkout (then re-bind the row), or teach the materializer to ignore non-origin remotes (or take an
  allowlist).
  **Requires human:** choose between removing the `upstream` remote and allowing non-origin remotes.
- [ ] [manual:2026-11-14] **Revoke the pilot runner token.**
  The Azure pilot resource group was deleted on 2026-11-14. Revoke the
  fine-grained PAT `dotfiles-pilot-arc` (pilot repository only). Leave the
  general-purpose GitHub CLI token in place.
  **Requires human:** revoke the token in the GitHub web console.

- [ ] [manual:2026-11-01] **Enable VT-x and finish KVM access for the ARC runner pilot.**
  When physically at the Fedora host with firmware access and `sudo`, enable
  Intel Virtualization Technology (VT-x) in UEFI/BIOS and reboot. Verify `vmx`
  appears in `/proc/cpuinfo`, load `kvm_intel`, and confirm `/dev/kvm` exists.
  Then configure and verify the user's libvirt access, create the dedicated
  KVM-backed VM, and continue the ARC runner pilot deployment. Do not use
  software-emulated QEMU or run workflow jobs on the Fedora host as a substitute.
  **Requires human:** firmware access at the machine and `sudo`.

- [x] [manual:2026-10-30] **Move the Clockwork pages onto the system theme tokens.**
  Clockwork's templates each carry their own copy of the Midnight values. Replace
  them with the `var(--token)` names from `themes/portfolio-theme.css`, include the
  switcher, and add the vendored-copy parity test `crew-chief` uses. Other web
  surfaces (wiring-harness inventory, session-control, snowbridge pages) follow.
  Done, verified 2026-12-25: every Clockwork page loads the theme and tests require tokens;
  session-control and snowbridge follow it, and the wiring-harness PIN pages use it with fallbacks.

- [x] [manual:2026-10-28] **Disposition intake's private-name disclosure findings.**
  The portfolio audit flags four indexed files in intake on its current main (an
  email module and its test whose names match a private repository as a path
  segment, the settings example, and the changelog). Decide per file whether to
  rename, reword, or record the ordinary-word use as intended; do not weaken the
  audit.
  **Other repository:** `intake`, with the owner's choice per file.
  Done 2026-12-25: the disclosure audit passes on intake's current main.

- [ ] [manual:2026-10-23] **Re-enable GitHub Actions after billing and batch safeguards are ready.**
  Restore the per-repository Actions settings from the local attachment and
  preserve each repository’s recorded prior state. Before re-enabling, set and
  verify a personal Actions budget of $5/month with stop-usage enforcement,
  review any already-accrued usage, and add a hard per-run repository cap plus
  a CI workload/quota preflight. Re-enable one repository as a canary, verify
  the expected checks, then resume gradually. Leave Actions disabled if the
  budget or safeguards cannot be confirmed. Audit self-hosted runners registered
  to the account and its organizations, identify their hosts, and confirm no
  runner can accept jobs before restoring Actions.
  **Requires human:** Actions reads as enabled on all 56 repositories on 2026-12-23; confirm the budget and
  stop-usage setting and the runner audit in the web console, then close.
  attachment: actions-reenable-2026-10-23

- [ ] [manual:2026-10-20] **Expand portfolio-specific local model evaluations.**
  The first test-based coding-agent pilot is in crew-chief: each model repairs
  the same seeded failure in an isolated checkout, then the original test suite
  determines pass/fail and the local HTML report shows duration. Historical
  replay now has a wider local review of historical before/after test additions
  with green-old, red-old-with-new-tests, and green-reference checks. Add
  reviewed historical cases for more code repositories, compare cold-start and provided-failure
  context, and repeat each case enough times to estimate pass rate. Keep
  read-only routing and classification evaluations
  separate: compare a deterministic rules baseline with local decision models,
  scoring accuracy, false negatives, abstentions, latency, and GPU use.
  Consider Promptfoo for prompt/decision datasets and self-hosted Langfuse if
  traces and experiment comparison justify operating another service.
  Validate Ollama support before trying Tev1, and keep existing policy gates
  on consequential actions.
  A public PR candidate discovery and review sweep now generates ignored draft
  manifests and accepts only green-old/red-new/green-reference cases. Continue
  with repeated trials, prompt-context comparisons, and a separate workflow
  for authoring genuinely new regression assertions when a reviewed behavior
  specification exists.
  **Other repository:** `crew-chief`; it needs GPU runs on an idle machine.

- [ ] [manual:2026-10-17] **Publish the system-level tools as Fedora RPMs.**
  PyPI covers the Python packages; an RPM in the `casonk/tools` COPR project
  adds what pip cannot: systemd units, files in `/etc`, and system package
  dependencies. bit-byte-block is the first (its PR adds `packaging/`, which
  the others should copy). Next, in order: short-circuit (requires
  `wireguard-tools`, has units), crew-chief (ships a Podman Quadlet for the
  Ollama service), auto-pass (requires `keepassxc`), nordility (after it stops
  assuming a sibling auto-pass checkout and packages its config example and
  systemd installers), terminility (requires `tmux`). Before each, check that
  the installed package does not read files relative to a source checkout.
  The owner creates the COPR project once with a Fedora account. Debian
  packages and the AUR can follow.
  **Requires human:** create the COPR project with a Fedora account; packaging belongs in each tool's
  repository.

- [ ] [manual:2026-10-16] **Resolve PyPI distribution-name collisions.**
  The public repositories `intake`, `windshield`, and `magneto` cannot publish
  under their repository names because unrelated PyPI projects hold those
  names. Suggested distribution names are `receipt-intake`,
  `browser-windshield`, and `torrent-magneto`, respectively; their import names
  may stay unchanged. `clockwork` has the same collision and already declares
  `casonk-clockwork`, which can be published under that name after release
  review. The suggested names returned no PyPI project record on 2026-10-16;
  verify them again immediately before choosing a release name. Update
  metadata, docs, installed-wheel checks, and Trusted Publisher registration
  together for each rename.
  PyPI also rejected `auto-pass` as too similar to an existing project even
  though its project JSON endpoint returned 404. Suggested distribution name:
  `casonk-auto-pass` (no project record on 2026-10-18). Keep its import name;
  confirm the replacement name in PyPI's publisher form before release.
  **Requires human:** choose the names and register Trusted Publishers; the metadata changes belong in each
  package's repository.
- [ ] [manual:2026-10-15] **Disposition the local legacy-branch disclosure
  findings in `intake`.** The portfolio audit found 12 matching indexed files
  in a pre-rewrite local branch, while the local `main` and `origin/main`
  checks found none. Keep that branch and its unpublished content out of
  public pushes; review whether the legacy branch is still needed before
  retiring it through the existing branch lifecycle process.
  **Requires human:** decide whether the legacy branch in `intake` is still needed.
- [ ] [manual:2026-10-15] **Ask GitHub Support to purge rewritten history** — four
  history rewrites have left old commits reachable on GitHub by hash and
  through the read-only `refs/pull/*` refs of earlier pull requests:
  2026-10-11 (a live WireGuard listen port), 2026-10-14 (private repository
  names, nine public repositories), 2026-10-15 (per-commit AI attribution
  trailers) and 2026-10-24 (private repository names, three repositories).
  Open one ticket at <https://support.github.com/request> ("Remove sensitive
  data"). Prioritize the 2026-10-11, 2026-10-14 and 2026-10-24 sets, and
  include the 2026-10-15 set in the same ticket. The updated draft request,
  old and new commit IDs, and the pull-request descriptions as they were before
  their footers were removed are in the local attachment
  (`2026-10-15-github-support-purge`). The 2026-10-24 pre-rewrite bundles,
  commit maps, and ref snapshots are in the local `history-rewrite-20261024`
  backup. Do not paste hashes or removed values into a public issue. After
  Support confirms, check that an old hash returns 404, mark the matching item
  in each repository's backlog done, then delete the attachment and the
  pre-rewrite bundles in the `history-rewrite-*` folders. Every other clone
  must be moved with `scripts/realign_rewritten_checkouts.sh` or re-cloned and
  must never push old history back; its `legacy/pre-rewrite-*` branches stay
  local.
  **Requires human:** open the GitHub Support ticket.
### Network Exposure Hardening

- [ ] [manual:2026-06-26] **Server-side SSH hardening against DoS/brute-force** — On the
  Linux desktop SSH server, harden `sshd_config` and install connection rate limiting:
  (1) Set `ClientAliveInterval 60` / `ClientAliveCountMax 3` so stale server-side
  sessions are reaped (mirrors the client-side `~/.ssh/config` keepalive now in place).
  (2) Set `MaxAuthTries 3`, `LoginGraceTime 30`, `MaxStartups 10:30:100` to limit
  unauthenticated connection accumulation.
  (3) Install `fail2ban` (or configure `nftables` rate-limit rules) to ban IPs after
  repeated failed auth attempts — protect any port-forwarded SSH or WireGuard ingress.
  (4) Confirm `PasswordAuthentication no` and `PermitRootLogin no` in sshd_config.
  Related: see `util-repos/snowbridge` host-setup docs for the desktop's network/firewall context.
  **Requires human:** `sudo` changes to `sshd_config` and the firewall on the desktop.

- [ ] [manual:2026-06-26] **ttyd web terminal hardening** — The session-control webterm
  integration (via `SESSION_CONTROL_WEBTERM_URL`) proxies to a ttyd instance. Harden it:
  (1) Confirm ttyd binds only to loopback or VPN interface, never 0.0.0.0 publicly.
  (2) Set `--max-clients 5` (or appropriate limit) so a connection flood cannot exhaust
  file descriptors.
  (3) Set `--ping-interval 30` in ttyd so idle websocket connections are reaped server-side.
  (4) Configure Caddy rate limiting (`rate_limit` directive or middleware) in front of the
  ttyd endpoint so a single IP cannot open more than ~10 connections per minute.
  **Requires human:** loopback binding and `--ping-interval 30` were confirmed on 2026-12-23; adding
  `--max-clients` and Caddy rate limiting changes live privileged services.

- [ ] [manual:2026-06-26] **Router DoS protection settings audit** — Review the Aterm
  WG1200CR's SPI firewall and DoS-mitigation knobs through the private
  router-automation checkout's `show.py`. If the router exposes configurable
  SYN-flood or port-scan detection settings (check `DEVICE.ADVMENU` and
  `INET.WAN-1` service XML), enable them via `hedwig.cgi` and add the patches
  to that checkout's `harden.py` so they survive PSK rotations.
  **Requires human:** review and change settings on the live router.

### Other

- [ ] [manual:2026-10-11] **Job guard on macOS** — The guard depends on systemd's
  `ExecCondition=` and transient timers, and launchd has neither. Cover launchd
  jobs with a wrapper that runs the same `check` before the real command and
  reschedules itself, plus macOS readings for temperature and load. Until then
  scheduled jobs on the Mac run unguarded and without a time limit.
  Done in code 2026-12-23: the launchd runner applies the guard's classes, one-heavy-job lock and time limits, and
  reads macOS thermal throttling.
  **Requires human:** run a LaunchAgent on the Mac and confirm a deferral, the time limit and the `pmset` reading.
- [ ] [manual:2026-10-11] **Investigate workstation process crashes under load** — On
  2026-10-11 the Fedora desktop logged 25 core dumps in one day (`python3.14`, the
  VS Code server `node`, and `rg`) while the load average sat near 26 during the
  weekly archility render and a parallel portfolio sync. Pre-commit hooks and a
  pytest run died with SIGSEGV and passed on re-run. Establish whether this is
  resource exhaustion, a faulty package build, or hardware (memory); use
  `fedora-debugg` and `coredumpctl`. If it is contention, give the scheduled
  portfolio jobs a shared concurrency limit or load-aware start condition so
  overlapping timers and interactive work cannot stack up.
  **Requires human:** run a memory test if segfaults return; the retained core dumps (December on) hold none,
  and the job guard now limits overlapping jobs.

- [ ] [manual:2026-06-17] **Private local-only repositories** — Review each
  ignored-catalog local checkout, create a private remote only through the
  private-first workflow when appropriate, and keep names, paths, and push
  status in the ignored lifecycle plan.
  **Requires human:** decide which checkouts get a private remote and create them.

- [ ] [manual:2026-06-15] Add TMDB-backed watch suggestions to the clockwork
  to-watch page. Register for a free TMDB API key, then for each title in the
  library and watch list call `/movie/{id}/recommendations` and
  `/tv/{id}/recommendations`, deduplicate, rank by popularity, and surface
  results in a suggestion panel with poster, year, rating, and one-click "Add
  to list". Pairs with the existing Ollama suggestion panel as a higher-quality
  alternative.
  **Requires human:** register for a TMDB API key; the change itself belongs in `clockwork`.

- [ ] [manual:2026-06-13] Sign wiring-harness mobileconfig profiles with an
  Apple Developer certificate so iOS shows "Verified" rather than "Signed,
  Unverified". The `export_mtls_profile.py` script already accepts
  `--signing-cert` / `--signing-key`; just needs a Developer ID cert exported
  from Xcode/Keychain and the paths wired into the install invocation.
  **Requires human:** a paid Apple Developer certificate.

- [x] [manual:2026-06-11] Add post-refresh archive hooks to the private data
  application identified in the ignored lifecycle plan so its existing
  `manage_storage_archives.py auto` coverage runs after successful
  scheduled/manual data refreshes, not only when disk pressure crosses the
  configured high watermark.
  **Other repository:** the private data application's own repository.
  Done 2026-12-25: the weekly refresh compresses its debug output every time; caches and profiles stay on the
  disk threshold, because logins use them between refreshes.

- [ ] [manual:2026-06-11] Decide and implement the post-refresh pruning policy
  for `research-repos/zillow-public-data`: the existing archive tool currently
  shows both restored `data/` and `.zillow-generated-archives/data.tar.gz`;
  choose whether refreshes should prune restored generated data immediately or
  leave pruning to disk-pressure automation.
  **Requires human:** choose immediate pruning or disk-pressure pruning.

- [ ] [manual:2026-11-16] **Self-hosted CI runners: finish the private-repository move.** All 19 private repositories have an ephemeral runner scale set on the local K3s node (cap: 4 pods) and 16 of them run CI there through the `CI_RUNS_ON` repository variable. Left:
  - **Azure pool is live (2026-11-17):** the Azure VM was re-created, k3s, the ARC controller, the network policy and the `runner-auth` Secret are in place, and 21 `<repo>-azure` scale sets run with the runner image built on the VM. All 21 private repositories point at Azure (`python3 scripts/runner_pool.py status`); the local K3s scale sets are kept as the fallback (`runner_pool.py set local`). It costs about $1.07 a day on credits and the VM has 2 vCPU (2 jobs at a time), so a busy day queues; destroy it with `scripts/azure_runner_stack.sh destroy` when the credits end. `install-check` on a self-hosted pool is done in `casonk/.github` (push and pull-request runs use the repository's `CI_RUNS_ON` runner; the macOS/Windows matrix runs on dispatch or schedule), and a manual dispatch still runs the hosted matrix, which billing blocks.
  - **Windows runner broker: built, deployed and tested (2026-11-17).** A Linux pod creates a fresh Windows VM per job from a golden image through just-in-time runner configs and deletes it afterwards (`services/win-broker`, runbook section "Windows runner broker"); two repositories that test on Windows are opted in and their `install-check` Windows legs pass through it. Left: opt in more repositories as they claim Windows support (`runner_pool.py windows set`), rebake the image when the runner version moves, and decide whether any long job needs a longer time limit. macOS has no Azure option (hosted runners, a Mac you own, or AWS EC2 Mac).
  - A repository's `CI_RUNS_ON` only works if its workflow reads it: one private repository was changed on 2026-11-17 and another has no workflows yet, so neither used the self-hosted pool before.
  - Delete the runner token file under `~/.config/traction-control/arc-runner/`, and replace the shared fine-grained token with one per repository (or a GitHub App) before relying on this.
  - The Azure VM path is tested (all 19 repositories, same results as local, about 1.7x slower; see the runbook) and the VM was destroyed on 2026-11-16. Re-create it with `scripts/azure_runner_stack.sh apply` when the runners should leave this machine; size it above 2 vCPU if speed matters.
  - Re-run `scripts/verify_k3s_arc_runner.sh` after any Cilium or policy change.
  **Requires human:** replace and delete the live runner token, and choose which repositories to opt in.

- [ ] [inbox:2026-11-30] **Decide a home for universal-gate** (P3) — Review the proposed 'universal-gate' project
  documentation, which outlines a domain-agnostic intake state machine and event routing architecture using Apache
  Kafka. The material defines responsibilities including authentication, validation, normalization, provenance
  tracking, and immutable logging via a canonical event envelope. Determine whether to create a new repository for
  this system or merge its concepts into an existing portfolio repository. Do not implement the architecture; only
  decide its placement.
  **Requires human:** decide between a new repository and an existing one.
  <!-- inbox:r-1d775f4f -->

## In Progress

## Done

- [x] [manual:2026-06-15] Add tradility entry to clockwork — create a
  `GET /api/tradility-analysis` endpoint that reads
  `exports/tradility-analysis.json` and a `to-tradility.html` page that
  renders RSI and VWAP signals per ticker from the holdings aggregate.
  Backlog lives in `util-repos/tradility/BACKLOG.md`.
  Done 2026-12-23: already in Clockwork (`/api/tradility-analysis`, `to-tradility.html`).

- [x] [manual:2026-06-21] **Repair SSH/Git host config permissions** — Investigate and fix
  the host-level SSH configuration issue causing Git pushes to fail with
  `Bad owner or permissions on /etc/ssh/ssh_config.d/20-systemd-ssh-proxy.conf`.
  Standardize the fix so normal `git push` and `ssh -T git@github.com` work
  without one-off `GIT_SSH_COMMAND` overrides.
  Done 2026-12-23: no longer reproduces; `ssh -G github.com` parses the system configuration cleanly and the
  drop-in resolves to a root-owned 0644 file.

- [x] [manual:2026-12-23] **Review the first runs of the revived agent jobs** — template consolidation (next scheduled
  run) and the two-at-a-time Codecov repair batches for merged pull requests: check each does real work and that its
  output is landed rather than left uncommitted.
  Done 2026-12-23: the 2026-12-23 template consolidation run did real work (106 documents in 53 repositories
  reviewed, nothing to promote or land); the merged-pull-request Codecov batch opened two repair pull requests
  that merged with coverage passing.

- [x] [manual:2026-12-23] **Act on CI discovery results** — the scheduled CI repair job only lists failing
  repositories; a default branch stayed red for 21 days with nothing raised. Alert on, or repair, a candidate that
  persists, and tell a hosted-runner assignment failure apart from a test failure.
  Done 2026-12-23: discovery scans edited checkouts too, records runs that never got a runner as `no_runner`,
  and a branch red for 3 days is reported.

- [x] [manual:2026-12-23] **Stop the bug sweep leaving checkouts dirty** — it appends findings to each repository's
  `BACKLOG.md` and never commits them, so those checkouts are then skipped by the jobs that require a clean tree.
  Have it land its findings through a branch and pull request.
  Done 2026-12-23: `scripts/land_backlog_findings.py` puts the findings on a branch with a pull request after
  each sweep and restores the checkout.

- [x] [manual:2026-12-23] **Alert when a scheduled agent job has done no real work for too long** — exit status 0
  also covers a skipped run, which hid six months of skipped template consolidation.
  Done 2026-12-23: `scripts/agent_runs.py` reports a job with no real run for 7 days through the job-guard
  notifier.

- [x] [manual:2026-12-23] **Treat a deferred agent run as not done** — a deferred run exits 0, an open interactive
  session in this checkout holds back Codecov batches indefinitely, and a new worktree counts as recently edited.
  Done 2026-12-23: runs record their outcome (a deferred run is not done), the Codecov repair no longer waits
  on this checkout, and a new worktree or clone is not a recent edit.

- [x] [manual:2026-12-23] **Warn before the runner access token expires** — it expired and local K3s CI stopped; GitHub
  reports the expiry date in the `github-authentication-token-expiration` response header. Check it on a timer and
  alert with time to spare.
  Done 2026-12-23: `scripts/runner_token_expiry.py` with a daily timer template; install it with
  `scripts/install_runner_token_expiry.sh`.

- [x] [manual:2026-12-23] **Do not fail over to a runner pool that cannot take work** — failover moved repositories to the
  local pool while its controller was scaled to zero. Their queued runs keep them there, because a repository only
  returns to hosted runners when it has none. Check the pool's health before moving, and alert when no tier works.
  Done 2026-12-23: the local controller and listener and the Azure VM are checked before a move, a repository
  stranded on a broken pool returns to hosted, and an alert goes out when no pool works.

- [x] [manual:2026-11-30] **Report files a dataset backup could not list.** `state_dataset_backup.collect` skips a file it
  cannot `lstat` and `os.walk` ignores an unreadable directory, so both backup engines can leave files out and still
  report success. Count those errors and treat the dataset as incomplete.
  Done 2026-12-23: `collect` records unlistable and unreadable paths; both engines fail the run and keep the
  partial copy apart from complete ones.

- [x] [manual:2026-12-23] **Keep a whole-tree `pytest` run green** — the template
  `docs/templates/test_python_floor.py` is collected from the repository root and fails there.
  Done 2026-12-23: a root `conftest.py` leaves `docs/templates` out of collection;
  `tests/test_pytest_collection.py` covers it.

- [x] [manual:2026-12-23] **Record change triggers in the CI baseline** so new repositories start with them.
- [x] [manual:2026-12-23] **Plan CI artifact uploads.** Decided: repositories that build a Python package upload the
  wheel and sdist, and nothing else, through `casonk/.github` `python-build.yml`, only when the packaged files changed,
  kept 14 days. Each is under 0.5 MB, so private-repository storage is small. Script, documentation and vault
  repositories upload nothing. Never add local configuration, personal data or generated data to an artifact.
- [x] [manual:2026-12-23] **Roll out CI change triggers to every repository.** `casonk/.github` provides
  `change-detection.yml`; repositories with test or install jobs use it, and those with only short lint or validation
  jobs were left unfiltered, this one included.

- [x] [manual:2026-12-23] **Find why the K3s image refresh could not verify a restored image** — `verify.sh` ran
  once, straight after the rollout, before the service answered. It is now retried.

- [x] [bug-sweep:2026-12-09] **Medium: repo mail drops a re-send of the same file to a second repository.** Done 2026-12-23: the duplicate check and delivery id of addressed items include the destination.
- [x] [bug-sweep:2026-12-09] **Low: `repo_mail.py send` queues names the router never picks up.** Done 2026-12-23: `send` refuses them.

- [x] [bug-sweep:2026-12-22] **Medium: runner failover blames runs from the previous pool on the new one.** Done 2026-12-23: runs are timed from the later of the move and the latest attempt, and every queued run is re-queued on a move.
- [x] [bug-sweep:2026-12-22] **Medium: runner failover reports a move even when re-queuing fails.** Done 2026-12-23: a run is re-run once completed, stays pending in state until then, and failures are logged.
- [x] [bug-sweep:2026-12-22] **Medium: one `gh` timeout can strand a repository on a fallback pool.** Done 2026-12-23: each move is saved as it happens and a timeout is that repository's error.

- [x] [manual:2026-11-10] **Pre-commit hooks that failed on unmodified main in a worktree.** Done
  2026-11-14 in #140: the site tests point `PORTFOLIO_THEMES_LOCAL` at a file that is not there, and the
  private names were removed from the lesson. Re-checked 2026-12-01 on a detached worktree of `ac7b6d7`:
  `scripts/check_portfolio_privacy.sh` passed, and `tests/test_repository_visibility_ci.sh` passed,
  including the two site tests named in the item.

- [x] [bug-sweep:2026-11-29] **High — never prune complete Restic history after an incomplete snapshot.** Done
  2026-11-30: `backup_one` returns completeness, an incomplete snapshot is tagged and fails the run, retention is
  skipped, and tests cover exit 3 against real restic.

- [x] [manual:2026-11-20] **Run `resource_limits.py check` from the portfolio audit and on a timer.**
  `scripts/portfolio-audit.sh` runs `check --no-journal` and fails on exit 1. Warning lines are shown
  and do not fail the audit. A missing `limits.local.toml` skips the phase. The user journal stays on
  `resource-limits-observe-weekly` (`scripts/resource_limits_weekly.sh`, Sunday 07:00): it prints
  `observe` and then runs `check`, which warns when a peak is within 15% of its ceiling. The timer
  does not raise a limit. Install with `scripts/install_resource_limits_observe_systemd.sh`.

- [x] [manual:2026-06-17] **Publish workflow migration.** `sonetsim` calls the shared
  `python-build.yml` and keeps the PyPI upload job in the repository
  (`.github/workflows/python-publish.yml`). PyPI rejects an OIDC token from a
  reusable-workflow publish job, so this does not call
  `casonk/.github/.github/workflows/python-publish.yml`. The other seven
  repositories named with the original item already called the shared build
  workflow (checked 2026-10-10).

- [x] [manual:2026-11-01] **Tear down the ARC runner pilot.**
  The fine-grained PAT `dotfiles-pilot-arc` replaced the broad runner
  credential, and smoke run 43672499490 passed on `dotfiles-pilot`. On
  2026-11-14 `scripts/azure_runner_stack.sh destroy` deleted the pilot
  resource group, including the VM, managed disk, and static public IP.
  Bring a later pilot back with `apply`, then the existing k3s and ARC
  install helpers. Revoking `dotfiles-pilot-arc` remains a separate item.

- [x] [manual:2026-10-15] **Review scaffold-era baseline content across the portfolio.**
  A full `portfolio-audit.sh` run on 2026-10-28 over 50 checkouts reports zero
  baseline gaps (agent conventions, security policy, editorconfig, REFS-PUBLIC,
  repository descriptions, vault access, checkout currency). Its only open
  findings are private-name disclosures, tracked in the intake item.

- [x] [manual:2026-10-26] **Add agentic repo-description fidelity checks.**
  `scripts/check_repo_description.py` runs in `portfolio-audit.sh` and counts an
  empty description, filler wording ("Repository for ..."), or scaffold text as a
  gap; a self-named opener, template or fork wording, and an over-long
  description are advisory warnings. The weekly REFS audit prompt also reports
  descriptions that no longer match the README or `AGENTS.md` scope, without
  editing them. A lexical README-overlap score was tried and rejected as too
  noisy. Descriptions still change only through `repository.toml` and
  `repo_settings.py`.

- [x] [manual:2026-10-16] **Repair empty Python distributions before PyPI
  release.** These repositories ship scripts and data, not a package, so each of
  `short-circuit`, `shock-relay`, `snowbridge`, `wiring-harness`, `citegres`,
  `fred-public-data`, and `zillow-public-data` now carries the
  `Private :: Do Not Upload` classifier and PyPI rejects an upload of its empty
  wheel. Packaging a real interface remains an option per repository.

- [x] [manual:2026-10-15] **Align release notes with published tags.**
  `sonetsim` has versioned changelog entries for its three published releases and
  a note on its release-title/tag mismatch. `snowbridge` has no tags of its own
  on GitHub (its local tags are vendored upstream File Browser tags), so its
  unreleased-only changelog is accurate; never push those tags.

- [x] [manual:2026-10-11] **Native guard fields in clockwork.** Clockwork
  manifests accept `start_condition` and `time_limit`, rendered as
  `ExecCondition=` and `TimeoutStartSec=`/`RuntimeMaxSec=`; `job_guard.py install`
  leaves a unit that already carries the check alone. Adopting the fields in each
  repo's manifests is a separate, per-repo change.

- [x] [manual:2026-10-10] **Purge stale local git state on a schedule.**
  `scripts/portfolio_purge.py` removes merged or redundant branches and
  finished, unlocked worktrees, and is scheduled weekly through
  `config/clockwork/portfolio-purge.toml`. Worktree directories orphaned by a
  repository move are reported, with whether their contents are already in
  git, but never deleted automatically. The first run cleared about 140
  stale branches and worktrees from one workstation.

- [x] [manual:2026-06-17] **Tier 1** — Migrate the reviewed public repositories
  to reusable workflow callers. Private-repository migration and push details
  now live only in the ignored lifecycle report and plan.

- [x] [manual:2026-06-17] **Tier 2** — Add `skip-install` input to `python-ci.yml` reusable workflow,
  then migrate 5 pre-commit-only repos: traction-control, pit-box, short-circuit, snowbridge,
  wiring-harness. Add ruff check to pre-commit configs where applicable before migrating.

- [x] [manual:2026-06-17] **Tier 3** — Fix pyproject.toml `[dev]` extras then migrate 5 repos:
  `dyno-lab` (add ruff-format to [dev]); `nordility` (switch CI to pip install -e ".[dev]");
  `tachometer` (fix dyno-lab reference from PyPI name to git URL in [dev]);
  `citegres` (add networkx/matplotlib to [dev]); `zillow-public-data` (add deps to pyproject,
  handle PYTHONPATH). Add ruff check pre-commit hook to each before migrating.

- [x] [manual:2026-06-17] **Tier 5 — Per-repo decisions** (handle one at a time when ready):
  archility (unittest→pytest decision, PYTHONPATH=src, smoke test),
  auto-pass (smoke test, pinned tool versions),
  clockwork (drop redundant direct lint steps, then migrate),
  shock-relay (hybrid Python compile + ShellCheck — needs custom inline or new input),
  intake (pytest --tb=short → add pytest-args input, consolidate 2 jobs),
  fred-public-data (switch from requirements.txt to pyproject-based install),
  windshield (add ruff+pylint to [dev], add ruff hook to pre-commit). Private
  per-repository decisions are recorded in the ignored lifecycle plan.

- [x] [manual:2026-06-17] **Tier 6 — Major overhaul first** (handle when touching these repos):
  `sonetsim` — drop Python 3.8/3.9 (EOL), add [dev] extras, fix non-standard test paths;
  `pushshift_python` — resolve MPLCONFIGDIR env var need (conftest.py or new workflow input).

- [x] [manual:2026-08-30] **Add a disposable live-systemd activation test.**
  The opt-in Ubuntu Vagrant harness runs the real installer under its
  unprivileged user manager, uses an isolated fixture profile, verifies exact
  timer enabled/active sets across normal-to-autonomous and heavy-to-light
  reconciliation, and applies runtime-control masks before assertion so no
  synthetic workload can run.

- [x] [manual:2026-08-29] **Audit public history for private-name disclosures.**
  Rewrote and verified every affected public branch and tag, then regenerated
  the affected Gitleaks baselines. GitHub pull-request refs remain a hosted
  retention limitation outside ordinary branch/tag rewriting.

- [x] [manual:2026-08-29] **Secret-scan workflow migration.** All locally
  present repositories with Gitleaks configuration now use the shared
  full-history Secret Scan caller; the reusable-workflow host and templates are
  intentionally excluded from that caller check.

- [x] [manual:2026-08-29] **Place the previously root-level harness under
  `util-repos/` and maintain its portfolio registration** — Moved the active
  checkout under the standard utility-repository group, updated its VM staging
  path, and reconciled the ignored portfolio catalog. The registry-backed
  catalog validates and the portfolio audit discovers it at its new path.

- [x] [manual:2026-08-29] **Verify active secret scanning wherever gitleaks is
  configured** — Every present repository-level `.gitleaks.toml` now has the
  shared `secret-scan.yml` caller. No duplicate workflow additions are needed.

- [x] [manual:2026-08-29] **Add a first-class launchd backend to Clockwork** —
  Clockwork already provides deterministic validated user LaunchAgent rendering,
  installation guidance, strict unsupported-field rejection, and launchctl web
  controls. Traction Control delegates its explicit-label tier manifests to
  that backend while preserving its reviewed adapter for delay, jitter, and
  readiness behavior.

- [x] [manual:2026-08-29] **Clear the pre-existing private-name disclosures in
  public repository source** — Re-ran the registry-backed public-source audit
  after the prior remediation work; it reports zero tracked private-name
  disclosures across every registered public checkout. This closes current
  source exposure only. The separate public-history rewrite decision remains
  pending because old commits are still reachable.

- [x] [manual:2026-08-29] **Add a privacy-safe portfolio backlog index** — Added an ignored, owner-only renderer that combines the existing visibility registry and portfolio catalog with canonical repository backlogs. It emits opaque item IDs, state, priority, and generic blocker classes, never canonical wording; optional reviewed safe titles remain local.

- [x] [manual:2026-06-26] **KeePass-via-snowbridge macOS integration** — Mount the
  snowbridge SMB share on the Mac and access server KeePass vaults through it.
  Added `config/keepass-snowbridge.example.env` (host/path config, no passwords),
  `scripts/setup_keepass_snowbridge.sh` (one-time setup: installs keepassxc via
  Homebrew, stores SMB credentials in macOS Keychain, wires auto-pass profiles),
  `scripts/mount_snowbridge.sh` (idempotent mount via Keychain credential lookup),
  and `scripts/unmount_snowbridge.sh`. Passwords never touch disk — Keychain only.
  `--host` override on mount allows one-off remote connections over WireGuard/Tailscale.

- [x] [manual:2026-06-25] **P2 — Add scan resistance after exposure
  hardening** — migrated public WireGuard from default UDP `51820` to fixed
  a non-default UDP port, updated and exported client profiles/QR codes,
  preserved the restricted P1 zone policy, and verified live remote access.
  SSH remains on port 22 because it is not publicly forwarded. The non-default
  WireGuard port is defense-in-depth against opportunistic scans, not DoS
  prevention.

- [x] [manual:2026-06-25] **P1 — Constrain direct private services by
  interface/source policy** — moved `wg0` from unrestricted `trusted` into the
  default-target `wireguard` zone; allowlisted SSH, SMB, DNS, HTTP/HTTPS,
  Cockpit, RDP, HTTP/3, and forwarding; removed the duplicate trusted VPN
  source; and restored explicit Transmission peer ingress on the LAN zone.
  Reversible automation lives in
  `scripts/harden_firewalld_service_zones.sh`.

- [x] [manual:2026-06-25] **P0 — Narrow the active host firewall policy** —
  removed `1025-65535/tcp` and `1025-65535/udp` from the active and permanent
  `FedoraWorkstation` zone on `enp5s0`, preserved explicit WireGuard
  `51820/udp`, and independently verified the resulting runtime policy.
  Reversible apply/check/rollback automation lives in
  `scripts/harden_firewalld_high_ports.sh`.

- [x] [manual:2026-06-11] Add stale-age archive rotation to
  `util-repos/fedora-debugg` for ignored `artifacts/snapshot-*` directories.
  Implemented reversible repo-local move rotation with a manifest and restore
  command, wired it into `run_workflow.sh`, and rotated 171 user-owned stale
  snapshots into `artifacts/archive/snapshots/`. Four `nobody:nobody` snapshots
  remain active because they need an ownership/elevated cleanup decision.
