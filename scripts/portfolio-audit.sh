#!/usr/bin/env bash
# portfolio-audit.sh — daily governance audit across the portfolio
#
# Scans every git repository under PORTFOLIO_ROOT and reports:
#   - missing Tier-1 baseline files (README, LICENSE, AGENTS.md, BACKLOG.md, etc.)
#   - missing CHATHISTORY.md entry in .gitignore
#   - missing .pre-commit-config.yaml in non-doc code repos
#   - missing tracked baseline files, orphaned diagram renders, and tracked
#     local or runtime artifacts
#   - AGENTS.md files that exist but miss the shared agent conventions
#     (sudo boundary, portfolio standards backlink, session-memory boundary,
#     local CI verification) — see check_agents_md.py
#   - SECURITY.md files that exist but miss portfolio best-practice guidance
#   - GitHub descriptions in .github/repository.toml that are empty, open with
#     filler ("Repository for ..."), or are scaffold text (check_repo_description.py)
#   - a repository.toml with no topics, or a local CODE_OF_CONDUCT.md that is not
#     the Contributor Covenant 3.0 (check_community_standards.py)
#   - local-model serving drift: crew-chief's serving policy against the models
#     actually pulled (crew-chief policy check --live)
#   - KeePass vault access: every vault auto-pass is configured for must be
#     readable and writable by this login (auto-pass check-access)
#   - checkout currency: a checkout on its default branch must not be behind
#     origin, and a checkout on a work branch must not hold unpushed commits
#   - open pull requests: any PR the account authored that has sat open for more
#     than STALE_PR_DAYS (default 3) days
#   - local-state backups: the local configuration bundle and the dataset backups
#     must be recent and verified (local_state_bundle.py, state_dataset_backup.py)
#   - bulk storage: configured download/backup/dataset paths on flash instead of
#     a spinning disk (check_bulk_storage.py, docs/bulk-storage.md)
#   - resource limits: a hand-raised CPU or memory limit, a job with no approved
#     baseline, or an edited audit log (resource_limits.py check --no-journal).
#     Peak warnings need the user journal, so the weekly
#     resource-limits-observe timer runs that scan (docs/resource-limits.md).
#   - repo mail: drafted items unreviewed too long, stuck deliveries, expired
#     deliveries that cannot be removed, missing mailboxes, unusable archiving or
#     missing and mismatched archive copies (repo_mail.py status)
#
# Exit code 0 = everything clean; 1 = gaps found; 2 = setup error.
# Logs are written to LOG_DIR (default: ~/.local/share/portfolio-audit/).
# Run manually to verify: bash /path/to/portfolio-audit.sh

set -euo pipefail

# ── configuration ────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORTFOLIO_ROOT="${PORTFOLIO_ROOT:-$(cd "${SCRIPT_DIR}/../../.." && pwd)}"
LOG_DIR="${LOG_DIR:-${HOME}/.local/share/portfolio-audit}"
MAX_DEPTH=4
# ─────────────────────────────────────────────────────────────────────────────

TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
LOG_FILE="${LOG_DIR}/${TIMESTAMP}.log"
LATEST_LINK="${LOG_DIR}/latest.log"

mkdir -p "${LOG_DIR}"

log()  { echo "[$(date '+%H:%M:%S')] $*" | tee -a "${LOG_FILE}"; }
warn() { echo "[$(date '+%H:%M:%S')] WARN  $*" | tee -a "${LOG_FILE}"; }

TIER1_FILES=(
    README.md
    LICENSE
    .gitignore
    AGENTS.md
    LESSONSLEARNED.md
    BACKLOG.md
    .editorconfig
    SECURITY.md
    CHANGELOG.md
    REFS-PUBLIC.md
    docs/contributor-architecture-blueprint.md
    docs/diagrams/repo-architecture.puml
    docs/diagrams/repo-architecture.drawio
)

# GitHub serves these from the account-level `.github` repository to any repo
# that lacks its own, private repos included (verified against private repos
# carrying neither file). A repo without a local copy is therefore already
# covered, so requiring one here would report gaps that are closed — the same
# cry-wolf failure the concept-based AGENTS.md rewrite was meant to end.
#
# CODE_OF_CONDUCT.md and CONTRIBUTING.md belong here for the same reason and
# were missed when this list was introduced, producing eight false positives
# across the four repos that carry neither. Seeding local copies instead would
# duplicate centrally-managed files and let them drift; inheritance satisfies
# the baseline rather than exempting a repo from it.
#
# SECURITY.md is deliberately NOT here. The account default would satisfy
# GitHub, but the repos that lack one are credential- and network-adjacent and
# need boundaries a generic policy cannot state, and check_security_md.py reads
# the local file.
INHERITABLE_FILES=(
    CODE_OF_CONDUCT.md
    CONTRIBUTING.md
    .github/PULL_REQUEST_TEMPLATE.md
    .github/ISSUE_TEMPLATE/bug_report.md
    .github/ISSUE_TEMPLATE/feature_request.md
)

# Locate the account `.github` checkout by its remote rather than by path, so
# this keeps working if the directory is renamed or moved.
DEFAULTS_REPO=""
while IFS= read -r candidate; do
    remote="$(git -C "${candidate}" remote get-url origin 2>/dev/null || true)"
    case "${remote}" in
        */.github|*/.github.git) DEFAULTS_REPO="${candidate}"; break ;;
    esac
done < <(
    find "${PORTFOLIO_ROOT}" -maxdepth 4 -type d -name .git \
        ! -path "*/archive-repos/*" -exec test -f "{}/HEAD" ';' -print 2>/dev/null | sed 's|/.git$||' | sort
)

# Present in the defaults repo at any of the three locations GitHub accepts.
defaults_provide() {  # <relative-path>
    local rel="$1"
    [[ -n "${DEFAULTS_REPO}" ]] || return 1
    local bare="${rel#.github/}"
    [[ -e "${DEFAULTS_REPO}/${rel}" ]] && return 0
    [[ -e "${DEFAULTS_REPO}/${bare}" ]] && return 0
    [[ -e "${DEFAULTS_REPO}/docs/${bare}" ]] && return 0
    return 1
}

log "=== portfolio-audit daily run ==="
log "portfolio root : ${PORTFOLIO_ROOT}"
log "log file       : ${LOG_FILE}"
log ""

# ── discover repos ────────────────────────────────────────────────────────────
REPO_DIRS=()
while IFS= read -r repo_dir; do
    REPO_DIRS+=("${repo_dir}")
done < <(
    find "${PORTFOLIO_ROOT}" \
        -maxdepth "${MAX_DEPTH}" \
        -type d \
        -name ".git" \
        ! -path "*/archive-repos/*" \
        ! -path "*/vendor/filebrowser-upstream/*" -exec test -f "{}/HEAD" ';' -print \
    | sed 's|/.git$||' \
    | sort
)

log "found ${#REPO_DIRS[@]} repositories"
if [[ -n "${DEFAULTS_REPO}" ]]; then
    log "account defaults : ${DEFAULTS_REPO#${PORTFOLIO_ROOT}/}"
else
    warn "account defaults : none found — community-health files will be required per repo"
fi
log ""

# ── audit ─────────────────────────────────────────────────────────────────────
GAP_COUNT=0

repo_index=0
while (( repo_index < ${#REPO_DIRS[@]} )); do
    repo="${REPO_DIRS[$repo_index]}"
    rel="${repo#${PORTFOLIO_ROOT}/}"
    missing=()

    # Tier-1 baseline files
    for f in "${TIER1_FILES[@]}"; do
        [[ ! -f "${repo}/${f}" ]] && missing+=("$f")
    done

    # Tier-1 files that may instead be inherited from the account `.github`
    # repository. Only a gap when neither the repo nor the defaults repo has it.
    for f in "${INHERITABLE_FILES[@]}"; do
        if [[ ! -f "${repo}/${f}" ]] && ! defaults_provide "${f}"; then
            missing+=("$f (and no account-level default provides it)")
        fi
    done

    # One repo-wide AI contribution disclosure replaces per-commit attribution
    # (AGENTS.md rule 13). A repo without its own CONTRIBUTING.md inherits the
    # account default, which carries the same section.
    if [[ -f "${repo}/CONTRIBUTING.md" ]] \
        && ! grep -q '^## AI Contribution Disclosure' "${repo}/CONTRIBUTING.md"; then
        missing+=("CONTRIBUTING.md: AI Contribution Disclosure section")
    fi

    # AGENTS.md shared-convention checks (sudo boundary, portfolio standards
    # backlink, session-memory boundary, local CI verification). Concept-based,
    # not template-exact: the previous exact-string marker flagged three repos
    # that each carried a correct but differently-worded Sudo Boundary section.
    if [[ -f "${repo}/AGENTS.md" ]]; then
        agents_status=0
        set +e
        agents_output="$(
            python3 "${SCRIPT_DIR}/check_agents_md.py" \
                --repo "${repo}" \
                --repo-rel "${rel}" 2>&1
        )"
        agents_status=$?
        set -e

        case "${agents_status}" in
            0)
                ;;
            1)
                while IFS= read -r line; do
                    [[ -n "${line}" ]] && missing+=("AGENTS.md conventions: ${line}")
                done <<< "${agents_output}"
                ;;
            *)
                warn "${rel}: AGENTS.md checker error"
                while IFS= read -r line; do
                    [[ -n "${line}" ]] && warn "  checker: ${line}"
                done <<< "${agents_output}"
                exit 2
                ;;
        esac
    fi

    # GitHub description: flag only filler wording and scaffold text. Advisory
    # warnings are logged but do not count; whether the description still matches
    # the repository is the agentic REFS audit's review, not a regex's.
    description_status=0
    set +e
    description_output="$(
        python3 "${SCRIPT_DIR}/check_repo_description.py" \
            --repo "${repo}" \
            --repo-rel "${rel}" 2>&1
    )"
    description_status=$?
    set -e
    case "${description_status}" in
        0|1)
            while IFS= read -r line; do
                [[ -n "${line}" ]] || continue
                if [[ "${line}" == warning:* ]]; then
                    warn "${rel}: repository description ${line}"
                else
                    missing+=("repository description: ${line}")
                fi
            done <<< "${description_output}"
            ;;
        *)
            warn "${rel}: repository description checker error"
            while IFS= read -r line; do
                [[ -n "${line}" ]] && warn "  checker: ${line}"
            done <<< "${description_output}"
            exit 2
            ;;
    esac

    # Topics and code of conduct.
    standards_status=0
    set +e
    standards_output="$(python3 "${SCRIPT_DIR}/check_community_standards.py" --repo "${repo}" 2>&1)"
    standards_status=$?
    set -e
    case "${standards_status}" in
        0) ;;
        1)
            while IFS= read -r line; do
                [[ -n "${line}" ]] && missing+=("${line}")
            done <<< "${standards_output}"
            ;;
        *)
            warn "${rel}: community standards checker error: ${standards_output}"
            exit 2
            ;;
    esac

    # CHATHISTORY.md must be gitignored
    if ! grep -q "CHATHISTORY.md" "${repo}/.gitignore" 2>/dev/null; then
        missing+=(".gitignore missing CHATHISTORY.md")
    fi

    # .pre-commit-config.yaml for non-doc repos
    if [[ ! "$rel" =~ ^doc-repos ]] && [[ ! -f "${repo}/.pre-commit-config.yaml" ]]; then
        missing+=(".pre-commit-config.yaml")
    fi

    # SECURITY.md best-practice content checks
    security_status=0
    set +e
    security_output="$(
        python3 "${SCRIPT_DIR}/check_security_md.py" \
            --repo "${repo}" \
            --repo-rel "${rel}" 2>&1
    )"
    security_status=$?
    set -e

    case "${security_status}" in
        0)
            ;;
        1)
            while IFS= read -r line; do
                [[ -n "${line}" ]] && missing+=("SECURITY.md policy: ${line}")
            done <<< "${security_output}"
            ;;
        *)
            warn "${rel}: SECURITY.md checker error"
            while IFS= read -r line; do
                [[ -n "${line}" ]] && warn "  checker: ${line}"
            done <<< "${security_output}"
            exit 2
            ;;
    esac

    # Advisory: hard-coded CI Python lists and end-of-life requires-python floors
    # (docs/auto-upgrades.md). Reported as warnings, never as a failed audit.
    while IFS= read -r line; do
        [[ -n "${line}" ]] && warn "${rel}: ${line#*: }"
    done < <(python3 "${SCRIPT_DIR}/check_ci_python_versions.py" --repo "${repo}" 2>/dev/null || true)

    # The structure/artifact contract reads the Git index, so an untracked
    # scaffold cannot satisfy the baseline merely by existing on disk.
    quality_status=0
    set +e
    quality_output="$(
        PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/check_repository_quality.py" \
            --repo "${repo}" 2>&1
    )"
    quality_status=$?
    set -e
    case "${quality_status}" in
        0) ;;
        1)
            while IFS= read -r line; do
                [[ -n "${line}" ]] || continue
                # The worktree Tier-1 check already reports a wholly missing
                # file. Retain the index error when the file exists locally
                # but has not been staged/tracked.
                if [[ "${line}" == "quality check: required tracked file missing: "* ]]; then
                    required_path="${line#quality check: required tracked file missing: }"
                    [[ -f "${repo}/${required_path}" ]] || continue
                fi
                missing+=("${line}")
            done <<< "${quality_output}"
            ;;
        *)
            warn "${rel}: repository quality checker error"
            while IFS= read -r line; do
                [[ -n "${line}" ]] && warn "  checker: ${line}"
            done <<< "${quality_output}"
            exit 2
            ;;
    esac

    if (( ${#missing[@]} > 0 )); then
        warn "${rel}: ${#missing[@]} gap(s)"
        for m in "${missing[@]}"; do
            warn "  missing: ${m}"
        done
        GAP_COUNT=$(( GAP_COUNT + ${#missing[@]} ))
    else
        log "OK  ${rel}"
    fi
    repo_index=$(( repo_index + 1 ))
done

log ""

# ── private-name disclosure sweep ─────────────────────────────────────────────
# A private repository naming itself is not a disclosure; a private name inside
# a PUBLIC repository's tracked files is. Until now the disclosure audit ran
# against the control plane alone (`check_portfolio_privacy.sh` passes a single
# --root), so every other public repository was unaudited — which is how tracked
# directories named after private repositories went unnoticed in public repos.
DISCLOSURE_COUNT=0

# The registry is gitignored, so it exists only in the main checkout. Resolving
# it relative to this script would find nothing inside a linked worktree and
# skip the sweep — the same fail-open that let a disclosure through on
# 2026-08-23. Resolve the main checkout explicitly.
CONTROL_PLANE="$(cd "${SCRIPT_DIR}/.." && pwd)"
cp_common_dir="$(git -C "${CONTROL_PLANE}" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
if [[ -n "${cp_common_dir}" ]]; then
    cp_main="$(dirname "${cp_common_dir}")"
    if [[ "${cp_main}" != "${CONTROL_PLANE}" && -d "${cp_main}/config/repository-visibility" ]]; then
        CONTROL_PLANE="${cp_main}"
    fi
fi
VIS_DIR="${CONTROL_PLANE}/config/repository-visibility"
PRIVATE_REGISTRY="${TRACTION_CONTROL_PRIVATE_REPOS_CONFIG:-${VIS_DIR}/private.local.json}"
PUBLIC_REGISTRY="${TRACTION_CONTROL_PUBLIC_REPOS_CONFIG:-${VIS_DIR}/public.local.json}"
LOCAL_PRIVATE_REGISTRY="${TRACTION_CONTROL_LOCAL_PRIVATE_REPOS_CONFIG:-${VIS_DIR}/local-private.local.json}"
COMMON_WORDS_LIST="${TRACTION_CONTROL_COMMON_WORDS_CONFIG:-${VIS_DIR}/common-words.local.json}"
[[ -f "${COMMON_WORDS_LIST}" ]] || COMMON_WORDS_LIST=""

if [[ -f "${PRIVATE_REGISTRY}" && -f "${PUBLIC_REGISTRY}" ]]; then
    log "=== private-name disclosure sweep (local Git indexes of registry-public repos) ==="
    log "this sweep does not establish what the hosted default branch contains"
    # Under Bash 3 with nounset, expanding an empty array directly in a for
    # list raises an unbound-variable error. The conditional expansion keeps an
    # empty portfolio a valid no-op audit rather than a failed run.
    for repo in "${REPO_DIRS[@]+"${REPO_DIRS[@]}"}"; do
        rel="${repo#${PORTFOLIO_ROOT}/}"
        slug_url="$(git -C "${repo}" remote get-url origin 2>/dev/null || true)"
        [[ -n "${slug_url}" ]] || continue
        slug="${slug_url##*github.com[:/]}"
        slug="${slug%.git}"
        # Only audit repositories the public registry vouches for. Unregistered
        # or private repositories are skipped: fail-closed means we do not treat
        # unknown visibility as public and start reporting on it.
        grep -q "\"${slug}\"" "${PUBLIC_REGISTRY}" 2>/dev/null || continue

        set +e
        disclosure_output="$(
            PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/repository_visibility.py" \
                audit-private-disclosures \
                --private "${PRIVATE_REGISTRY}" \
                --public "${PUBLIC_REGISTRY}" \
                ${LOCAL_PRIVATE_REGISTRY:+--local-private "${LOCAL_PRIVATE_REGISTRY}"} \
                ${COMMON_WORDS_LIST:+--common-words "${COMMON_WORDS_LIST}"} \
                --root "${repo}" 2>&1
        )"
        disclosure_status=$?
        set -e

        if (( disclosure_status != 0 )); then
            hits="$(grep -c '^error:' <<< "${disclosure_output}" || true)"
            warn "${rel}: ${hits} indexed file(s) name a private repository in this local checkout"
            while IFS= read -r line; do
                [[ "${line}" == error:* ]] && warn "  ${line#error: }"
            done <<< "${disclosure_output}"
            DISCLOSURE_COUNT=$(( DISCLOSURE_COUNT + hits ))
        fi
    done
    if (( DISCLOSURE_COUNT == 0 )); then
        log "no private repository names in the scanned local Git indexes"
    fi
else
    warn "disclosure sweep SKIPPED: visibility registry not found at ${PRIVATE_REGISTRY}"
    warn "  this run proves nothing about private-name disclosure in public repos"
fi

# ── local-model serving policy ───────────────────────────────────────────────
# Which engine serves each local model is a reviewed, evidence-backed decision
# kept in crew-chief's config/serving-policy.toml. A model pulled without an
# entry, a cited benchmark that is missing, or a reviewed entry without
# evidence is a governance gap like a missing baseline file.
log ""
log "=== serving policy ==="
POLICY_COUNT=0
CREW_CHIEF_REPO=""
for repo in "${REPO_DIRS[@]}"; do
    case "$(git -C "${repo}" remote get-url origin 2>/dev/null || true)" in
        */crew-chief|*/crew-chief.git) CREW_CHIEF_REPO="${repo}"; break ;;
    esac
done
if [[ -z "${CREW_CHIEF_REPO}" ]]; then
    log "serving policy SKIPPED: no crew-chief checkout found"
elif [[ ! -f "${CREW_CHIEF_REPO}/config/serving-policy.toml" ]]; then
    log "serving policy SKIPPED: ${CREW_CHIEF_REPO#${PORTFOLIO_ROOT}/} has no config/serving-policy.toml on its checked-out branch"
else
    set +e
    policy_output="$(
        PYTHONPATH="${CREW_CHIEF_REPO}/src" \
            CREW_CHIEF_SERVING_POLICY="${CREW_CHIEF_REPO}/config/serving-policy.toml" \
            python3 -m crew_chief policy check --live 2>&1
    )"
    policy_status=$?
    set -e
    case "${policy_status}" in
        0)
            while IFS= read -r line; do
                [[ "${line}" == warning:* ]] && warn "serving policy: ${line#warning: }"
            done <<< "${policy_output}"
            log "serving policy matches the pulled models"
            ;;
        1)
            while IFS= read -r line; do
                case "${line}" in
                    error:*) warn "serving policy: ${line#error: }"; POLICY_COUNT=$(( POLICY_COUNT + 1 )) ;;
                    warning:*) warn "serving policy: ${line#warning: }" ;;
                esac
            done <<< "${policy_output}"
            ;;
        *)
            # Ollama down or the policy unreadable: report, but do not count it
            # as drift — this run cannot see what is pulled.
            warn "serving policy check could not run: $(tail -1 <<< "${policy_output}")"
            ;;
    esac
fi

# ── KeePass vault access ─────────────────────────────────────────────────────
# A sync service that rewrites a vault under another account leaves it
# unreadable for this login, and every consumer then fails with a misleading
# "not readable". auto-pass names each such vault and the fix.
log ""
log "=== vault access ==="
VAULT_COUNT=0
AUTO_PASS_REPO=""
for repo in "${REPO_DIRS[@]}"; do
    case "$(git -C "${repo}" remote get-url origin 2>/dev/null || true)" in
        */auto-pass|*/auto-pass.git) AUTO_PASS_REPO="${repo}"; break ;;
    esac
done
if [[ -z "${AUTO_PASS_REPO}" ]]; then
    log "vault access SKIPPED: no auto-pass checkout found"
elif [[ ! -f "${AUTO_PASS_REPO}/config/auto-pass.env.local" ]]; then
    log "vault access SKIPPED: ${AUTO_PASS_REPO#${PORTFOLIO_ROOT}/} has no config/auto-pass.env.local"
else
    set +e
    vault_output="$(
        cd "${AUTO_PASS_REPO}" && PYTHONPATH="${AUTO_PASS_REPO}/src" \
            python3 -m auto_pass --env-file config/auto-pass.env.local check-access 2>&1
    )"
    vault_status=$?
    set -e
    case "${vault_status}" in
        0) log "${vault_output#ok: }" ;;
        1)
            while IFS= read -r line; do
                [[ "${line}" == error:* ]] || continue
                warn "vault access: ${line#error: }"
                VAULT_COUNT=$(( VAULT_COUNT + 1 ))
            done <<< "${vault_output}"
            ;;
        *)
            # An older auto-pass without the command, or a broken setup: say so
            # without counting it as drift, since this run cannot see the vaults.
            warn "vault access check could not run: $(tail -1 <<< "${vault_output}")"
            ;;
    esac
fi

# ── checkout currency ────────────────────────────────────────────────────────
# A checkout that has drifted behind origin runs old code, and commits left on a
# local-only work branch are stranded: on 2026-10-28 nineteen checkouts sat on
# unpushed audit branches, some holding real work. Dirty trees are another
# session's in-flight edits and are not counted. A failed fetch (no SSH agent
# under a timer, offline) is reported and the last-fetched refs are used.
log ""
log "=== checkout currency ==="
STALE_COUNT=0
for repo in "${REPO_DIRS[@]+"${REPO_DIRS[@]}"}"; do
    rel="${repo#${PORTFOLIO_ROOT}/}"
    git -C "${repo}" remote get-url origin >/dev/null 2>&1 || continue
    branch="$(git -C "${repo}" branch --show-current 2>/dev/null || true)"
    [[ -n "${branch}" ]] || continue
    if ! timeout 20 git -C "${repo}" fetch -q --prune origin >/dev/null 2>&1; then
        warn "${rel}: currency check could not fetch origin; using last-fetched refs"
    fi
    default_ref="$(git -C "${repo}" symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null || true)"
    default_ref="${default_ref:-origin/main}"
    git -C "${repo}" rev-parse -q --verify "${default_ref}" >/dev/null 2>&1 || continue
    counts="$(git -C "${repo}" rev-list --left-right --count "HEAD...${default_ref}" 2>/dev/null || true)"
    [[ -n "${counts}" ]] || continue
    read -r _ahead behind <<< "${counts}"
    if [[ "${branch}" == "${default_ref#origin/}" ]]; then
        if (( behind > 0 )); then
            warn "${rel}: ${branch} is ${behind} commit(s) behind ${default_ref}"
            STALE_COUNT=$(( STALE_COUNT + 1 ))
        fi
    else
        unpushed="$(git -C "${repo}" rev-list --count HEAD --not --remotes 2>/dev/null || echo 0)"
        if (( unpushed > 0 )); then
            warn "${rel}: on '${branch}' with ${unpushed} commit(s) not on any remote"
            STALE_COUNT=$(( STALE_COUNT + 1 ))
        fi
    fi
done
(( STALE_COUNT > 0 )) || log "every scanned checkout is current or fully pushed"

# ── open pull requests ───────────────────────────────────────────────────────
# Generated PRs (architecture diagrams, REFS refreshes) are merged by hand, and on
# 2026-10-28 thirty-nine had piled up unmerged. A PR left open this long is
# either ready to merge or stale and should be closed.
log ""
log "=== open pull requests ==="
STALE_PR_COUNT=0
STALE_PR_DAYS="${STALE_PR_DAYS:-3}"
if ! command -v gh >/dev/null 2>&1 || ! gh auth status >/dev/null 2>&1; then
    log "open pull requests SKIPPED: gh is not installed or not authenticated"
else
    stale_cutoff="$(python3 -c "import datetime as d,sys; print((d.date.today()-d.timedelta(days=int(sys.argv[1]))).isoformat())" "${STALE_PR_DAYS}")"
    set +e
    stale_prs="$(gh search prs --author @me --state open --created "<${stale_cutoff}" --limit 100 \
        --json repository,number,title,createdAt \
        -q '.[] | "\(.repository.nameWithOwner)#\(.number) \(.title) (opened \(.createdAt[0:10]))"' 2>&1)"
    stale_status=$?
    set -e
    if (( stale_status != 0 )); then
        warn "open pull requests check could not run: $(tail -1 <<< "${stale_prs}")"
    else
        while IFS= read -r line; do
            [[ -n "${line}" ]] || continue
            warn "open for over ${STALE_PR_DAYS} days: ${line}"
            STALE_PR_COUNT=$(( STALE_PR_COUNT + 1 ))
        done <<< "${stale_prs}"
        (( STALE_PR_COUNT > 0 )) || log "no pull request has been open for over ${STALE_PR_DAYS} days"
    fi
fi

# ── README badges ────────────────────────────────────────────────────────────
# Every active repository's README carries a generated badge block under its title
# (docs/readme-badges.md). It is rebuilt from facts about the repository, so a renamed
# workflow, a changed license or a new Python floor shows up here as drift.
log ""
log "=== README badges ==="
BADGE_COUNT=0
if ! command -v gh >/dev/null 2>&1 || ! gh auth status >/dev/null 2>&1; then
    log "README badges SKIPPED: gh is not installed or not authenticated"
elif [[ ! -f "${PRIVATE_REGISTRY}" || ! -f "${PUBLIC_REGISTRY}" ]]; then
    log "README badges SKIPPED: no visibility registry"
else
    badge_args=(--private "${PRIVATE_REGISTRY}" --public "${PUBLIC_REGISTRY}")
    [[ -f "${LOCAL_PRIVATE_REGISTRY}" ]] && badge_args+=(--local-private "${LOCAL_PRIVATE_REGISTRY}")
    set +e
    badge_output="$(PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/readme_badges.py" "${badge_args[@]}" check --all 2>&1)"
    badge_status=$?
    set -e
    case "${badge_status}" in
        0) log "every README badge block is current" ;;
        1)
            while IFS= read -r line; do
                [[ -n "${line}" ]] || continue
                [[ "${line}" == *" repositories checked, "* ]] && continue
                warn "README badges: ${line}"
                BADGE_COUNT=$(( BADGE_COUNT + 1 ))
            done <<< "${badge_output}"
            ;;
        *) warn "README badge check could not run: $(tail -1 <<< "${badge_output}")" ;;
    esac
fi

# ── bulk storage on flash ────────────────────────────────────────────────────
# Downloads, backups and dataset mirrors belong on a spinning disk (docs/bulk-storage.md). The checker reads each
# repository's local env files and config/bulk-storage.local.toml and reports any bulk path on flash or on a medium it
# cannot identify.
log ""
log "=== bulk storage ==="
BULK_COUNT=0
set +e
bulk_output="$(PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/check_bulk_storage.py" --root "${PORTFOLIO_ROOT}" \
    --config "${BULK_STORAGE_CONFIG:-${SCRIPT_DIR}/../config/bulk-storage.local.toml}" 2>&1)"
bulk_status=$?
set -e
case "${bulk_status}" in
    0) log "every configured bulk path is on a spinning disk" ;;
    1)
        while IFS= read -r line; do
            [[ -n "${line}" ]] || continue
            warn "bulk storage: ${line}"
            BULK_COUNT=$(( BULK_COUNT + 1 ))
        done <<< "${bulk_output}"
        ;;
    *) warn "bulk storage check could not run: $(tail -1 <<< "${bulk_output}")" ;;
esac

# ── resource limits ──────────────────────────────────────────────────────────
# Raising a job's CPU quota, memory ceiling, or companion count is a recorded
# decision (docs/resource-limits.md). This pass fails when the registry is above
# the approved baseline, a job has no baseline, or the audit log was edited.
# It does not read the user journal: 30 days of `journalctl --user` is slow enough
# to stay on the weekly resource-limits-observe timer, which prints peaks and the
# near-ceiling warnings. Set RESOURCE_LIMITS_WITH_JOURNAL=1 to include them here.
# Any warning line is shown and does not count.
log ""
log "=== resource limits ==="
RESOURCE_LIMIT_COUNT=0
LIMITS_DIR="${RESOURCE_LIMITS_DIR:-${SCRIPT_DIR}/../config/resource-limits}"
if [[ ! -f "${LIMITS_DIR}/limits.local.toml" ]]; then
    log "resource limits SKIPPED: no config/resource-limits/limits.local.toml"
else
    check_args=(--dir "${LIMITS_DIR}" check)
    if [[ "${RESOURCE_LIMITS_WITH_JOURNAL:-}" != "1" ]]; then
        check_args+=(--no-journal)
    fi
    set +e
    limits_output="$(PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/resource_limits.py" "${check_args[@]}" 2>&1)"
    limits_status=$?
    set -e
    while IFS= read -r line; do
        [[ -n "${line}" ]] || continue
        case "${line}" in
            warning:*) warn "resource limits: ${line#warning: }" ;;
            FAIL:*)
                warn "resource limits: ${line#FAIL: }"
                RESOURCE_LIMIT_COUNT=$(( RESOURCE_LIMIT_COUNT + 1 ))
                ;;
            ok:*) log "resource limits: ${line#ok: }" ;;
            error:*) warn "resource limits: ${line#error: }" ;;
        esac
    done <<< "${limits_output}"
    if (( limits_status != 0 && limits_status != 1 )); then
        warn "resource limits check could not run"
        RESOURCE_LIMIT_COUNT=$(( RESOURCE_LIMIT_COUNT + 1 ))
    elif (( limits_status == 1 && RESOURCE_LIMIT_COUNT == 0 )); then
        RESOURCE_LIMIT_COUNT=1
    fi
fi

# ── local-state backups ──────────────────────────────────────────────────────
# Ignored local configuration, keys and datasets exist nowhere else (docs/local-state-backup.md). A backup that stops
# running is invisible until the day it is needed, so the audit fails when either one is older than its limit, or when
# the newest dataset generation was never verified.
log ""
log "=== local-state backups ==="
STATE_BACKUP_COUNT=0
if [[ ! -f "${LOCAL_STATE_CONFIG:-${SCRIPT_DIR}/../config/local-state.local.toml}" ]]; then
    log "local configuration bundle SKIPPED: no config/local-state.local.toml"
else
    set +e
    bundle_output="$(PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/local_state_bundle.py" --portfolio-root "${PORTFOLIO_ROOT}" status --max-age-days "${LOCAL_STATE_MAX_AGE_DAYS:-2}" 2>&1)"
    bundle_status=$?
    set -e
    if (( bundle_status == 0 )); then
        log "local configuration bundle is current"
    else
        while IFS= read -r line; do
            [[ -n "${line}" ]] || continue
            case "${line}" in
                *"never been backed up"*|*"days ago"*) warn "local state: ${line}"; STATE_BACKUP_COUNT=$(( STATE_BACKUP_COUNT + 1 )) ;;
            esac
        done <<< "${bundle_output}"
    fi
fi
if [[ ! -f "${STATE_DATASETS_CONFIG:-${SCRIPT_DIR}/../config/state-datasets.local.toml}" ]]; then
    log "dataset backups SKIPPED: no config/state-datasets.local.toml"
else
    set +e
    dataset_output="$(PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/state_dataset_backup.py" status --max-age-days "${DATASET_BACKUP_MAX_AGE_DAYS:-3}" 2>&1)"
    dataset_status=$?
    set -e
    case "${dataset_status}" in
        0) log "every dataset backup is current and verified" ;;
        1)
            while IFS= read -r line; do
                [[ "${line}" == *"no backup"* || "${line}" == *"STALE"* || "${line}" == *"NOT VERIFIED"* ]] || continue
                warn "dataset backup: ${line}"
                STATE_BACKUP_COUNT=$(( STATE_BACKUP_COUNT + 1 ))
            done <<< "${dataset_output}"
            ;;
        *) warn "dataset backup check could not run: $(tail -1 <<< "${dataset_output}")" ;;
    esac
    if grep -q '^\[restic\]' "${STATE_DATASETS_CONFIG:-${SCRIPT_DIR}/../config/state-datasets.local.toml}"; then
        set +e
        restic_output="$(PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/state_restic_backup.py" status --max-age-days "${DATASET_BACKUP_MAX_AGE_DAYS:-3}" 2>&1)"
        restic_status=$?
        set -e
        case "${restic_status}" in
            0) log "every restic dataset backup is current" ;;
            1)
                while IFS= read -r line; do
                    [[ "${line}" == *"no backup"* || "${line}" == *"STALE"* || "${line}" == *"no restic repository"* ]] || continue
                    warn "restic backup: ${line}"
                    STATE_BACKUP_COUNT=$(( STATE_BACKUP_COUNT + 1 ))
                done <<< "${restic_output}"
                ;;
            *) warn "restic backup check could not run: $(tail -1 <<< "${restic_output}")" ;;
        esac
    fi
fi

# ── repo mail ────────────────────────────────────────────────────────────────
# Drafted backlog items wait for a person (docs/repo-mail.md). The audit fails when one has waited too long, a
# delivery is stuck, an expired delivery cannot be removed, a repository has lost its mailboxes, archiving is
# unusable, or an archive has lost or mismatched a copy.
log ""
log "=== repo mail ==="
MAIL_COUNT=0
MAIL_CONFIG="${REPO_MAIL_CONFIG:-${SCRIPT_DIR}/../config/repo-mail.local.toml}"
if [[ ! -f "${MAIL_CONFIG}" ]]; then
    log "repo mail SKIPPED: no config/repo-mail.local.toml"
else
    set +e
    mail_output="$(PYTHONDONTWRITEBYTECODE=1 python3 "${SCRIPT_DIR}/repo_mail.py" --config "${MAIL_CONFIG}" status --check 2>&1)"
    mail_status=$?
    set -e
    while IFS= read -r line; do
        case "${line}" in
            "attention: "*)
                warn "repo mail: ${line#attention: }"
                MAIL_COUNT=$(( MAIL_COUNT + 1 ))
                ;;
            *"waiting for review"*) log "repo mail: ${line}" ;;
        esac
    done <<< "${mail_output}"
    if (( mail_status != 0 && MAIL_COUNT == 0 )); then
        warn "repo mail check could not run: $(tail -1 <<< "${mail_output}")"
        MAIL_COUNT=1
    fi
fi

log ""
log "=== done ==="
log "repos scanned  : ${#REPO_DIRS[@]}"
log "total gaps     : ${GAP_COUNT}"
log "disclosures    : ${DISCLOSURE_COUNT}"
log "serving policy : ${POLICY_COUNT}"
log "vault access   : ${VAULT_COUNT}"
log "stale checkouts: ${STALE_COUNT}"
log "stale open PRs : ${STALE_PR_COUNT}"
log "README badges  : ${BADGE_COUNT}"
log "bulk on flash  : ${BULK_COUNT}"
log "resource limits: ${RESOURCE_LIMIT_COUNT}"
log "state backups  : ${STATE_BACKUP_COUNT}"
log "repo mail      : ${MAIL_COUNT}"
log ""

# keep a stable symlink to the most recent log
ln -sf "${LOG_FILE}" "${LATEST_LINK}"

if (( DISCLOSURE_COUNT > 0 )); then
    log "ACTION REQUIRED: ${DISCLOSURE_COUNT} indexed file(s) in local checkouts of registry-public repositories name a private repository; check the branch before inferring hosted exposure"
fi
if (( GAP_COUNT > 0 || DISCLOSURE_COUNT > 0 || POLICY_COUNT > 0 || VAULT_COUNT > 0 || STALE_COUNT > 0 || STALE_PR_COUNT > 0 || BADGE_COUNT > 0 || BULK_COUNT > 0 || RESOURCE_LIMIT_COUNT > 0 || STATE_BACKUP_COUNT > 0 || MAIL_COUNT > 0 )); then
    log "ACTION REQUIRED: open ${LATEST_LINK} and apply fixes"
    exit 1
fi
exit 0
