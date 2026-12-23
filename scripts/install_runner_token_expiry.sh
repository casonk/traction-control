#!/usr/bin/env bash
# Install the runner token expiry check (as your user). Renders the template with this checkout's path
# into the ignored config/clockwork/runner-token-expiry.toml and installs it through Clockwork.
#
# Usage: bash scripts/install_runner_failover.sh [--render-only]
#   CLOCKWORK_DIR  Clockwork checkout (default: ../clockwork)
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE="${REPO_ROOT}/config/clockwork/runner-token-expiry.toml.template"
MANIFEST="${REPO_ROOT}/config/clockwork/runner-token-expiry.toml"
CLOCKWORK_DIR="${CLOCKWORK_DIR:-${REPO_ROOT}/../clockwork}"

sed "s#__REPO_ROOT__#${REPO_ROOT}#g" "${TEMPLATE}" > "${MANIFEST}"
printf 'rendered %s\n' "${MANIFEST}"
[[ "${1:-}" == "--render-only" ]] && exit 0

[[ -d "${CLOCKWORK_DIR}" ]] || { printf 'error: Clockwork not found at %s (set CLOCKWORK_DIR)\n' "${CLOCKWORK_DIR}" >&2; exit 1; }
(cd "${CLOCKWORK_DIR}" && python3 -m clockwork install --manifest "${MANIFEST}" --target systemd-user)
XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(/usr/bin/id -u)}" /usr/bin/systemctl --user daemon-reload
XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(/usr/bin/id -u)}" /usr/bin/systemctl --user enable --now runner-token-expiry.timer
printf 'installed runner-token-expiry.timer\n'
