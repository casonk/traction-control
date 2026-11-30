#!/usr/bin/env bash
# build_k3s_arc_runner_image.sh — build and push the K3s CI runner image. The recipe is deploy/k3s/build-image.sh,
# which the daily image refresh runs too.
set -euo pipefail
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../deploy/k3s/build-image.sh" "$@"
