#!/bin/bash
# The website and API inside the vp-studio-web pod. The repository is on the shared NFS,
# mounted at /home/ahmed, so every path is the same as on the old POC machine.
set -euo pipefail
export HOME=/home/ahmed
cd "$HOME/workspace/vp-pipeline-studio"
mkdir -p /tmp/caddy var
cat > /tmp/caddy/Caddyfile <<CADDY
{
	admin off
	storage file_system /tmp/caddy/data
}
:8080 {
	encode zstd gzip
	handle /api/* {
		reverse_proxy 127.0.0.1:8000
	}
	handle {
		root * $PWD/frontend/dist
		@built path /assets/*
		header @built Cache-Control "public, max-age=31536000, immutable"
		try_files {path} /index.html
		file_server
	}
}
CADDY
(cd backend && exec env \
  VPS_KEYFRAME_BACKEND=tracelift VPS_TRACELIFT_API_URL=http://vp-studio-keyframe:8765 \
  VPS_TRACELIFT_TRANSFER_FILES=true \
  VPS_MODEL_BACKEND=rembrand VPS_REMBRAND_API_URL=http://vp-studio-propagation:8766 \
  .venv/bin/uvicorn vp_studio.main:app --host 127.0.0.1 --port 8000) &
"$HOME/.local/opt/caddy/caddy" run --config /tmp/caddy/Caddyfile --adapter caddyfile &
# If either stops, stop the pod, so Kubernetes starts it again.
wait -n
exit 1
