#!/bin/bash
# Open the app running on GKE: a private tunnel from this laptop to the vp-studio pod.
# Then open http://localhost:5273. Ctrl+C closes it.
#
# The tunnel reconnects by itself when it drops (it does whenever the pod's container
# restarts, for example after tools/gke/update_code.sh).
gcloud container clusters get-credentials rembrand-ai-cluster1a --location us-central1 --project rembrand-ai >/dev/null 2>&1
if (exec 3<>/dev/tcp/127.0.0.1/5273) 2>/dev/null; then
  echo "Port 5273 is already in use on this laptop: another tunnel (or program) has it."
  echo "If http://localhost:5273 shows the app, it is already open. Otherwise close that program first."
  exit 1
fi
trap 'echo; echo "Tunnel closed."; exit 0' INT TERM
echo "The app is at http://localhost:5273 while this runs. Ctrl+C to close."
while true; do
  kubectl port-forward deploy/vp-studio 5273:8080 2>&1 | grep --line-buffered -v -E "^Handling connection|^Forwarding from|write: broken pipe"
  echo "$(date +%H:%M:%S) The tunnel dropped; reconnecting in 3 seconds (Ctrl+C to stop)."
  sleep 3
done
