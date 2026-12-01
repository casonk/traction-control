#!/usr/bin/env bash
# Render and optionally enable the repo mail user timer (router, inbox agents, expiry).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE_PATH="${REPO_ROOT}/config/clockwork/repo-mail.toml.template"
UNIT_TARGET_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
CLOCKWORK_REPO_DEFAULT="${REPO_ROOT}/../clockwork"
CLOCKWORK_REPO="${CLOCKWORK_REPO:-${CLOCKWORK_REPO_DEFAULT}}"
INTERVAL="10min"
ON_STARTUP_SEC="5min"
RENDER_ONLY=0
UNINSTALL=0

usage() {
  cat <<'USAGE'
Usage: install_repo_mail_systemd.sh [options]

Render the repo mail user service and timer via Clockwork and enable the timer.
It runs scripts/repo_mail.py run. No sudo.

Options:
  --render-only          Write unit files only; skip daemon-reload/enable.
  --uninstall            Disable the timer and remove the unit files.
  --interval DURATION    Wait between runs. Default: 10min
  --unit-dir DIR         Override the target unit directory.
  --clockwork-repo PATH  Override the sibling Clockwork checkout.
USAGE
}

fail() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

escape_sed_replacement() {
  printf '%s' "$1" | sed 's/[&|]/\\&/g'
}

user_systemctl() {
  XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" systemctl --user "$@"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --render-only) RENDER_ONLY=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --interval) [[ $# -ge 2 ]] || fail "$1 requires a value"; INTERVAL="$2"; shift 2 ;;
    --unit-dir) [[ $# -ge 2 ]] || fail "$1 requires a value"; UNIT_TARGET_DIR="$2"; shift 2 ;;
    --clockwork-repo) [[ $# -ge 2 ]] || fail "$1 requires a value"; CLOCKWORK_REPO="$2"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) fail "unknown argument: $1" ;;
  esac
done

[[ "${EUID}" -ne 0 ]] || fail "run as the desktop user, not root"

if (( UNINSTALL )); then
  user_systemctl disable --now repo-mail.timer || true
  rm -f -- "${UNIT_TARGET_DIR}/repo-mail.service" "${UNIT_TARGET_DIR}/repo-mail.timer"
  user_systemctl daemon-reload
  printf 'removed repo-mail\n'
  exit 0
fi

[[ -f "${TEMPLATE_PATH}" ]] || fail "missing template: ${TEMPLATE_PATH}"
if command -v clockwork >/dev/null 2>&1; then
  CLOCKWORK_CMD=(clockwork)
else
  [[ -d "${CLOCKWORK_REPO}/src/clockwork" ]] || fail "clockwork not found at ${CLOCKWORK_REPO}"
  export PYTHONPATH="${CLOCKWORK_REPO}/src${PYTHONPATH:+:${PYTHONPATH}}"
  CLOCKWORK_CMD=(python3 -m clockwork)
fi

TMP_MANIFEST="$(mktemp)"
trap 'rm -f "${TMP_MANIFEST}"' EXIT
sed \
  -e "s|__REPO_ROOT__|$(escape_sed_replacement "${REPO_ROOT}")|g" \
  -e "s|__ON_STARTUP_SEC__|$(escape_sed_replacement "${ON_STARTUP_SEC}")|g" \
  -e "s|__INTERVAL__|$(escape_sed_replacement "${INTERVAL}")|g" \
  "${TEMPLATE_PATH}" > "${TMP_MANIFEST}"

"${CLOCKWORK_CMD[@]}" install \
  --manifest "${TMP_MANIFEST}" \
  --target systemd-user \
  --unit-dir "${UNIT_TARGET_DIR}"

(( RENDER_ONLY )) && exit 0

user_systemctl daemon-reload
user_systemctl enable --now repo-mail.timer
printf 'enabled repo-mail.timer from %s\n' "${UNIT_TARGET_DIR}"
