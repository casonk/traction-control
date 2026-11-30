#!/usr/bin/env bash
# verify-image.sh [IMAGE] — start IMAGE (default: the live tag) as a runner-like pod and run the tools CI relies on.
# Exit 0 only if all of them ran; exit 2 when nothing could be verified.
#
# It always pulls. Runner pods use IfNotPresent, so after a promotion or a rollback this is what makes the node hold
# the image the tag now names. The pod runs no workflow code.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/k3s.yaml}"
KUBECTL="${KUBECTL:-kubectl}"
NS=arc-runners
IMAGE="${1:-localhost:5000/arc-runner:2.338.2}"
POD="image-check-$$"
"$KUBECTL" get ns "$NS" >/dev/null 2>&1 || { echo "no namespace $NS: nothing was verified" >&2; exit 2; }
cleanup() { "$KUBECTL" -n "$NS" delete pod "$POD" --ignore-not-found --wait=false >/dev/null 2>&1 || true; }
trap cleanup EXIT

manifest() {
  cat <<MANIFEST
apiVersion: v1
kind: Pod
metadata:
  name: $POD
  namespace: $NS
  labels: {app.kubernetes.io/component: runner}
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  activeDeadlineSeconds: 600
  securityContext: {runAsNonRoot: true, runAsUser: 1001, runAsGroup: 123, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: check
      image: $IMAGE
      imagePullPolicy: Always
      securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}}
      resources:
        requests: {cpu: 100m, memory: 128Mi}
        limits: {cpu: "1", memory: 512Mi}
      command: [bash, -c]
      args:
        - |
          set -eu
          test -x /home/runner/run.sh
          /home/runner/bin/Runner.Listener --version | tail -n 1
          shellcheck --version >/dev/null
          age --version
          ruby --version
          jq --version
          git --version
          python3 --version
          echo image-check-passed
MANIFEST
}

# The namespace allows only a few pods, so busy runners can leave no room for a while.
created=
for _ in $(seq 1 "${CREATE_ATTEMPTS:-60}"); do
  if problem="$(manifest | "$KUBECTL" -n "$NS" apply -f - 2>&1)"; then created=1; break; fi
  sleep "${POLL_SECONDS:-10}"
done
[ -n "$created" ] || { echo "FAIL could not create the check pod: $problem" >&2; exit 1; }
phase=
for _ in $(seq 1 120); do
  phase="$("$KUBECTL" -n "$NS" get pod "$POD" -o jsonpath='{.status.phase}' 2>/dev/null || true)"
  case "$phase" in Succeeded | Failed) break ;; esac
  sleep "${POLL_SECONDS:-5}"
done
output="$("$KUBECTL" -n "$NS" logs "$POD" 2>&1 || true)"
printf '%s\n' "$output"
if [ "$phase" = Succeeded ] && grep -qx image-check-passed <<<"$output"; then
  echo "ok   $IMAGE runs the CI tools"
else
  echo "FAIL $IMAGE did not pass (pod phase: ${phase:-unknown})"
  exit 1
fi
