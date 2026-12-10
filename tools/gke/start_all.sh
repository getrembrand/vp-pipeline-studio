#!/bin/bash
# Everything in the one vp-studio pod: the keyframe model, the propagation model, the API
# and the web server, started by the same script as on the old POC machine. The pod's data
# disk is mounted at /home/ahmed, so every path is the same as there.
set -uo pipefail
export HOME=/home/ahmed
# GKE puts the node's NVIDIA driver and tools here, not in the image.
export PATH="/usr/local/nvidia/bin:$PATH"
export LD_LIBRARY_PATH="/usr/local/nvidia/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cd "$HOME/workspace/vp-pipeline-studio"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader || true
tools/poc/services.sh start
# Stay up while all four listen; if one stops, stop the pod so Kubernetes starts it again.
while sleep 30; do
  for port in 8765 8766 8000 8080; do
    if ! (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
      echo "port $port stopped"; tools/poc/services.sh status; exit 1
    fi
  done
done
