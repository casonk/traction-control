#!/usr/bin/env bash
# verify.sh — prove the live runner image starts and runs the CI tools. The network boundary is a separate check:
# scripts/verify_k3s_arc_runner.sh.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$HERE/verify-image.sh"
