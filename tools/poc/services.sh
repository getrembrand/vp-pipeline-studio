#!/bin/bash
# The POC's four services, on the machine that runs them (run this ON the POC machine).
#
#   tools/poc/services.sh start     start what is not running
#   tools/poc/services.sh stop      stop all four
#   tools/poc/services.sh restart   stop, then start (needed after the code changes)
#   tools/poc/services.sh web       only the web server again (after the front end or the
#                                   password changed); running jobs are not touched
#   tools/poc/services.sh models    only the two model services again (after their code
#                                   changed); the app and its jobs are kept
#   tools/poc/services.sh status    say what is up, and what the GPU is doing
#
#   port 8765  keyframe model service    log: var/tracelift_serve.log
#   port 8766  propagation model service log: var/ripple_serve.log
#   port 8000  the app's API             log: var/api.log
#   port 8080  the web server (Caddy)    log: var/web.log
#              It serves the built front end, compressed, and passes /api to the API.
#              Once a password is set (tools/poc/set_password.sh) it also serves the app
#              on the internet, on ports 80 and 443, behind that password.
#
# Ports 8765, 8766, 8000 and 8080 listen on 127.0.0.1 only: a laptop reaches 8080 through
# an SSH tunnel. Only the password-protected site on 80 and 443 is open to the internet.
# The two models share the one GPU by taking turns (tools/gpu_turn.py).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT" && mkdir -p var
export PATH="$HOME/.local/opt/node22/bin:$PATH"
PORTS=(8765 8766 8000 8080)
NAMES=("keyframe model" "propagation model" "API" "web server")
CADDY="$HOME/.local/opt/caddy/caddy"
USERS="$ROOT/var/caddy/users" # written by set_password.sh; its presence publishes the app

# Is anything listening on the port? This is what "up" means here. The owner of a port
# cannot always be read (not for the web server, and not for a service on its way out),
# so being up is never judged by finding a process.
listening() {
  if command -v ss >/dev/null; then
    [ -n "$(ss -ltnH "sport = :$1" 2>/dev/null)" ]
  else # images without iproute2 (the GKE pod): try to connect instead
    (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
  fi
}

# The process to stop for a port, or nothing. Never fails.
pid_on() {
  if [ "$1" = 8080 ]; then
    pgrep -u "$(id -u)" -x caddy | head -1 || true
  else
    ss -ltnpH "sport = :$1" 2>/dev/null | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2 || true
  fi
}

# The machine's address on the internet, as a name a certificate can be issued for.
public_host() {
  local ip
  ip="$(curl -s -m 3 -H "Metadata-Flavor: Google" \
    "http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip" ||
    true)"
  if [ -n "$ip" ]; then echo "${ip//./-}.sslip.io"; fi
}

# Build the front end when its sources are newer than the last build.
build_web() {
  if [ ! -f frontend/dist/index.html ] ||
    [ -n "$(find frontend/src frontend/index.html frontend/package.json \
      -newer frontend/dist/index.html -print -quit)" ]; then
    echo "Building the front end"
    (cd frontend && npm run build > ../var/web_build.log 2>&1) ||
      {
        echo "The front end did not build: see var/web_build.log" >&2
        return 1
      }
  fi
}

write_caddyfile() {
  mkdir -p var/caddy
  local host
  host="$(public_host)"
  {
    printf '%s\n' \
      "{" \
      "	admin off" \
      "	storage file_system $ROOT/var/caddy/data" \
      "}" \
      "(app) {" \
      "	encode zstd gzip" \
      "	handle /api/* {" \
      "		reverse_proxy 127.0.0.1:8000" \
      "	}" \
      "	handle {" \
      "		root * $ROOT/frontend/dist" \
      "		@built path /assets/*" \
      "		header @built Cache-Control \"public, max-age=31536000, immutable\"" \
      "		try_files {path} /index.html" \
      "		file_server" \
      "	}" \
      "}" \
      "# For the tunnel: this machine only, no password. Any host name, so both" \
      "# http://localhost:5273 and http://127.0.0.1:5273 work through it." \
      "http://:8080 {" \
      "	bind 127.0.0.1" \
      "	import app" \
      "}"
    if [ -s "$USERS" ] && [ -n "$host" ]; then
      printf '%s\n' \
        "# On the internet, behind the shared password." \
        "$host {" \
        "	basic_auth {" \
        "		import $USERS" \
        "	}" \
        "	import app" \
        "}"
    fi
  } > var/caddy/Caddyfile
}

start() {
  if ! listening 8765; then
    nohup models/tracelift/env/bin/python tools/tracelift/serve.py --loras models/tracelift \
      --models "$HOME/models" --work var/tracelift_work --port 8765 \
      --peer http://127.0.0.1:8766 --preload > var/tracelift_serve.log 2>&1 < /dev/null &
  fi
  if ! listening 8766; then
    nohup models/ripple/env/bin/python tools/ripple/serve.py \
      --lora models/ripple/lora/LTX25_Ripple_v11.safetensors --models "$HOME/models" \
      --work "$ROOT/var/ripple_work" --port 8766 --peer http://127.0.0.1:8765 --preload \
      > var/ripple_serve.log 2>&1 < /dev/null &
  fi
  # Each runs in a subshell whose own output goes to the log, so nothing keeps the calling
  # terminal or SSH session open.
  if ! listening 8000; then
    (cd backend && exec env VPS_KEYFRAME_BACKEND=tracelift \
      VPS_TRACELIFT_API_URL=http://127.0.0.1:8765 VPS_TRACELIFT_TRANSFER_FILES=true \
      VPS_MODEL_BACKEND=rembrand VPS_REMBRAND_API_URL=http://127.0.0.1:8766 \
      nohup .venv/bin/uvicorn vp_studio.main:app --host 127.0.0.1 --port 8000) \
      > var/api.log 2>&1 < /dev/null &
  fi
  if ! listening 8080; then
    build_web
    write_caddyfile
    nohup "$CADDY" run --config var/caddy/Caddyfile --adapter caddyfile \
      > var/web.log 2>&1 < /dev/null &
  fi
  # The model services import their libraries before they listen: wait for all four.
  for _ in $(seq 1 30); do
    waiting=""
    for port in "${PORTS[@]}"; do listening "$port" || waiting=1; done
    [ -z "$waiting" ] && break
    sleep 1
  done
}

# Stop what listens on the given ports, and wait until the ports are free: a service with
# a model loaded takes a while to let go. After 40 s, what is left is stopped hard.
stop_ports() {
  local port pid busy
  for port in "$@"; do
    pid="$(pid_on "$port")"
    if [ -n "$pid" ]; then kill "$pid"; fi
  done
  for _ in $(seq 1 40); do
    busy=""
    for port in "$@"; do if listening "$port"; then busy=1; fi; done
    [ -z "$busy" ] && return 0
    sleep 1
  done
  for port in "$@"; do
    pid="$(pid_on "$port")"
    if [ -n "$pid" ]; then kill -9 "$pid"; fi
  done
  sleep 1
}

status() {
  for i in "${!PORTS[@]}"; do
    if listening "${PORTS[$i]}"; then
      echo "port ${PORTS[$i]}  ${NAMES[$i]}: up"
    else
      echo "port ${PORTS[$i]}  ${NAMES[$i]}: NOT running"
    fi
  done
  nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader 2>/dev/null ||
    echo "GPU: nvidia-smi does not answer"
  # Where each model is: on the GPU, waiting in memory, or not loaded yet (loading).
  for port in 8765 8766; do
    curl -s -m 3 "http://127.0.0.1:$port/health" 2>/dev/null |
      python3 -c "import json,sys; d=json.load(sys.stdin); print(\"port $port  model: \" + {\"gpu\": \"on the GPU\", \"memory\": \"waiting in memory\", \"none\": \"not loaded yet\"}.get(d.get(\"model\"), \"unknown\"))" 2>/dev/null ||
      true
  done
  if [ -s "$USERS" ]; then
    echo "On the internet, with the password: https://$(public_host)"
  else
    echo "Not on the internet (no password is set: tools/poc/set_password.sh)"
  fi
}

case "${1:-status}" in
  start)
    start
    status
    ;;
  stop)
    stop_ports "${PORTS[@]}"
    status
    ;;
  restart)
    stop_ports "${PORTS[@]}"
    start
    status
    ;;
  models)
    stop_ports 8765 8766
    start
    status
    ;;
  web)
    stop_ports 8080
    start
    status
    ;;
  status) status ;;
  *)
    echo "usage: $0 start|stop|restart|models|web|status" >&2
    exit 2
    ;;
esac
