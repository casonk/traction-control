#!/usr/bin/env bash
# build-image.sh — build the K3s CI runner image (the upstream runner plus the CI tools) and push it to the in-cluster
# registry. No sudo. Needs crew-chief's deploy/k3s/push-image.sh (it owns the registry address).
#
# scripts/k3s_image_refresh.py runs this too, so the version below stays a literal. The Containerfile, verify-image.sh
# and the scale-set template must name the same one.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
CREW_CHIEF="${CREW_CHIEF_DIR:-$REPO/../crew-chief}"
IMAGE="localhost/arc-runner:2.338.2"
CONTEXT="config/github-runners/k3s/runner-image"
[ -x "$CREW_CHIEF/deploy/k3s/push-image.sh" ] || { echo "cannot find crew-chief's push-image.sh; set CREW_CHIEF_DIR" >&2; exit 1; }
if [ -z "${ALLOW_DIRTY:-}" ] && [ -n "$(git -C "$REPO" status --porcelain -- "$CONTEXT")" ]; then
  echo "$CONTEXT has uncommitted changes; the image would not match what is committed. Commit them, or set ALLOW_DIRTY=1." >&2
  exit 1
fi
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
cp "$REPO/config/github-runners/k3s/runner-image/Containerfile" "$WORK/Containerfile"
# No layer cache: a cached upgrade step would keep the packages of the day it first ran.
podman build --pull=newer --no-cache -t "$IMAGE" -f "$WORK/Containerfile" "$WORK"
"$CREW_CHIEF/deploy/k3s/push-image.sh" "$IMAGE" "${IMAGE#localhost/}"
