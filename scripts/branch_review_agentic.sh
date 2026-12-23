#!/usr/bin/env bash
# branch_review_agentic.sh — have an agent settle the branches portfolio_purge.py cannot.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORTFOLIO_ROOT="${PORTFOLIO_ROOT:-$(cd "${REPO_ROOT}/../.." && pwd)}"
PROMPT_FILE="${PROMPT_FILE:-${REPO_ROOT}/config/prompts/branch-review-agentic.md}"
LOG_DIR="${LOG_DIR:-${HOME}/.local/share/branch-review-agentic}"
# claude by default: the codex sandbox cannot reach the gh login, so it cannot open pull requests.
PROVIDER_REQUESTED="${BRANCH_REVIEW_AGENTIC_PROVIDER:-claude}"
MODEL_REQUESTED="${BRANCH_REVIEW_AGENTIC_MODEL:-}"
LIST_ONLY=0

fail() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --list-only) LIST_ONLY=1; shift ;;
    --provider) PROVIDER_REQUESTED="$2"; shift 2 ;;
    --help|-h)
      printf 'Usage: branch_review_agentic.sh [--list-only] [--provider auto|claude|codex|copilot]\n'
      exit 0
      ;;
    *) fail "unknown argument: $1" ;;
  esac
done

source "${REPO_ROOT}/scripts/lib/agentic_provider.sh"

[[ -f "${PROMPT_FILE}" ]] || fail "missing prompt file: ${PROMPT_FILE}"
RUN_DIR="${LOG_DIR}/$(date +%Y%m%d-%H%M%S)"
mkdir -p "${RUN_DIR}"
REVIEW_FILE="${RUN_DIR}/review.tsv"
AGENT_OUTPUT_FILE="${RUN_DIR}/agent-output.txt"
PROMPT_RUNTIME_FILE="${RUN_DIR}/prompt.txt"

# Dry run: list what is left without deleting anything.
python3 "${REPO_ROOT}/scripts/portfolio_purge.py" --portfolio-root "${PORTFOLIO_ROOT}" \
  --remote-branches --review-file "${REVIEW_FILE}" >"${RUN_DIR}/purge-dry-run.log"

count="$(awk 'NR > 1 && NF' "${REVIEW_FILE}" | wc -l)"
printf 'info: %s branch(es) need review (%s)\n' "${count}" "${REVIEW_FILE}"
(( LIST_ONLY == 0 )) || exit 0
if (( count == 0 )); then
  agentic_outcome done "nothing to do"
  exit 0
fi

agentic_defer_if_busy "${REPO_ROOT}"

# Back up every listed branch first, so no deletion depends on the agent being right.
while IFS= read -r repo; do
  refs=()
  while IFS=$'\t' read -r row_repo kind branch _; do
    [[ "${row_repo}" == "${repo}" ]] || continue
    if [[ "${kind}" == "remote" ]]; then refs+=("refs/remotes/origin/${branch}"); else refs+=("refs/heads/${branch}"); fi
  done < <(tail -n +2 "${REVIEW_FILE}")
  git -C "${repo}" bundle create -q "${RUN_DIR}/$(basename "${repo}").bundle" "${refs[@]}" --not origin/main \
    || fail "could not back up the branches of ${repo}; nothing was reviewed"
done < <(tail -n +2 "${REVIEW_FILE}" | cut -f1 | sort -u)

PROVIDER="$(agentic_resolve_provider "${PROVIDER_REQUESTED}" "${MODEL_REQUESTED}")" \
  || fail "no ready agent provider found"

{
  cat "${PROMPT_FILE}"
  printf '\nRun directory: %s\n\n```tsv\n' "${RUN_DIR}"
  cat "${REVIEW_FILE}"
  printf '```\n'
} >"${PROMPT_RUNTIME_FILE}"

run_codex() {
  local cmd=(codex exec --sandbox workspace-write --color never -C "${REPO_ROOT}" --add-dir "${PORTFOLIO_ROOT}")
  [[ -z "${MODEL_REQUESTED}" ]] || cmd+=(--model "${MODEL_REQUESTED}")
  "${cmd[@]}" - <"${PROMPT_RUNTIME_FILE}"
}

run_claude() {
  local cmd=(claude --print --output-format text --permission-mode bypassPermissions
    --dangerously-skip-permissions --add-dir "${PORTFOLIO_ROOT}" --no-session-persistence)
  [[ -z "${MODEL_REQUESTED}" ]] || cmd+=(--model "${MODEL_REQUESTED}")
  "${cmd[@]}" "$(cat "${PROMPT_RUNTIME_FILE}")"
}

run_copilot() {
  local cmd=(copilot --prompt "$(cat "${PROMPT_RUNTIME_FILE}")" --yolo --no-ask-user
    --add-dir "${PORTFOLIO_ROOT}" --silent)
  [[ -z "${MODEL_REQUESTED}" ]] || cmd+=(--model "${MODEL_REQUESTED}")
  "${cmd[@]}"
}

status=0
agentic_run_with_fallback "${AGENT_OUTPUT_FILE}" "${PROVIDER_REQUESTED}" "${MODEL_REQUESTED}" || status=$?
ln -sfn "${AGENT_OUTPUT_FILE}" "${LOG_DIR}/latest-output.txt"
exit "${status}"
