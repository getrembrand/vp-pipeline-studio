#!/bin/bash
# Ship this laptop's code to the vp-studio pod on GKE. The code goes into the ConfigMap
# vp-studio-code, which the pod's container unpacks onto the disk each time it starts; then
# the container is restarted. The pod itself keeps running, so its GPU node is kept. The
# models, environments and shots on the disk are not touched. Kubernetes keeps a ConfigMap under 1 MB, so only what the pod runs is sent.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
# The built front end must match the sources: build it when they are newer.
if [ ! -f frontend/dist/index.html ] ||
  [ -n "$(find frontend/src frontend/index.html -newer frontend/dist/index.html -print -quit)" ]; then
  echo "Building the front end"
  (cd frontend && PATH="$HOME/.local/opt/node22/bin:$PATH" npm run build >/dev/null)
fi
out="$(mktemp -d)"
tar czf "$out/vpcode.tgz" --exclude=__pycache__ --exclude='*.pyc' \
  backend/src backend/pyproject.toml frontend/dist/index.html frontend/dist/assets \
  tools/gke tools/poc/services.sh tools/poc/machine.sh tools/ripple tools/tracelift \
  tools/gpu_turn.py tools/video/film_assets.py README.md
size=$(stat -c %s "$out/vpcode.tgz")
echo "code package: $((size / 1024)) KB"
[ "$size" -lt 1000000 ] || { echo "too big for a ConfigMap" >&2; exit 1; }
kubectl create configmap vp-studio-code --from-file=vpcode.tgz="$out/vpcode.tgz" \
  --dry-run=client -o yaml | kubectl apply --server-side --force-conflicts -f -
# Restart only the container, not the pod: the pod, and the GPU node it holds, are kept.
# The pod sees a changed ConfigMap only after a short while, and the container unpacks it
# when it starts, so wait until the pod has the new package first.
if [ "${1:-}" != "--no-restart" ]; then
  pod=$(kubectl get pods -l app=vp-studio -o jsonpath='{.items[0].metadata.name}')
  want=$(sha256sum "$out/vpcode.tgz" | cut -d' ' -f1)
  echo "Waiting for the pod to see the new code (up to 3 minutes)"
  for _ in $(seq 1 36); do
    have=$(kubectl exec "$pod" -- sha256sum /vpcode/vpcode.tgz 2>/dev/null | cut -d' ' -f1)
    [ "$have" = "$want" ] && break
    sleep 5
  done
  [ "$have" = "$want" ] || { echo "The pod did not get the new code; nothing was restarted." >&2; exit 1; }
  before=$(kubectl get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}')
  # Stopping the web server makes the pod's watchdog (start_all.sh) restart the container.
  kubectl exec "$pod" -- pkill -x caddy || true
  echo "Restarting the services in $pod (same pod, same GPU node)"
  for _ in $(seq 1 30); do
    now=$(kubectl get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}')
    [ "$now" != "$before" ] && break
    sleep 5
  done
  [ "$now" != "$before" ] || { echo "The container did not restart." >&2; exit 1; }
  kubectl wait --for=condition=Ready "pod/$pod" --timeout=600s
fi
rm -r "$out"
