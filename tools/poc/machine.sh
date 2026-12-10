#!/bin/bash
# Work with the POC machine from a laptop (run this ON THE LAPTOP).
#
#   tools/poc/machine.sh ssh-config   write the "A100-machine-moawad" entry in ~/.ssh/config (again after the
#                                     machine was stopped and started: its address changes)
#   tools/poc/machine.sh status       is the machine on, and are the four services up?
#   tools/poc/machine.sh push         copy this laptop's code to the machine (not the samples)
#   tools/poc/machine.sh push-samples copy samples/POC_Bekasi to the machine
#   tools/poc/machine.sh start|stop|restart   the four services on the machine
#   tools/poc/machine.sh models       restart only the two model services (after their code
#                                     changed); the app and its jobs are kept
#   tools/poc/machine.sh autostart on|off   start the services, models preloading, every
#                                     time the machine boots (a system service; asks sudo)
#   tools/poc/machine.sh open         tunnel to the app; then open http://localhost:5273
#   tools/poc/machine.sh publish      put the app on the internet behind a shared password
#                                     (asks for the password); "unpublish" takes it off
#
# Starting and stopping the machine itself is done in the cloud console.
set -euo pipefail
INSTANCE="${POC_INSTANCE:-moawad-dev-2}"
ZONE="${POC_ZONE:-us-central1-c}"
PROJECT="${POC_PROJECT:-rembrand-ai}"
HOST_ALIAS="${POC_HOST_ALIAS:-A100-machine-moawad}"
REMOTE_DIR="${POC_REMOTE_DIR:-workspace/vp-pipeline-studio}"
LOCAL_PORT="${POC_LOCAL_PORT:-5273}"
SSH_CONFIG="${POC_SSH_CONFIG:-$HOME/.ssh/config}"
KEY="$HOME/.ssh/google_compute_engine"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

describe() {
  gcloud compute instances describe "$INSTANCE" --zone "$ZONE" --project "$PROJECT" --format="value($1)"
}

ssh_config() {
  local state ip id begin end
  state="$(describe status)"
  [ "$state" = RUNNING ] || { echo "$INSTANCE is $state. Start it in the cloud console first." >&2; exit 1; }
  ip="$(describe 'networkInterfaces[0].accessConfigs[0].natIP')"
  id="$(describe id)"
  [ -f "$KEY" ] || { echo "No key at $KEY. Run once: gcloud compute ssh $INSTANCE --zone $ZONE --project $PROJECT" >&2; exit 1; }
  begin="# >>> $HOST_ALIAS, written by machine.sh"
  end="# <<< $HOST_ALIAS"
  mkdir -p "$(dirname "$SSH_CONFIG")" && touch "$SSH_CONFIG" && chmod 600 "$SSH_CONFIG"
  # Drop the old entry, then write the new one.
  sed -i "/^$begin\$/,/^$end\$/d" "$SSH_CONFIG"
  # A file that does not end in a line break would get the entry glued to its last line.
  [ -z "$(tail -c1 "$SSH_CONFIG")" ] || echo >> "$SSH_CONFIG"
  cat >> "$SSH_CONFIG" <<EOF
$begin
Host $HOST_ALIAS
    HostName $ip
    User $(whoami)
    IdentityFile $KEY
    IdentitiesOnly yes
    UserKnownHostsFile ~/.ssh/google_compute_known_hosts
    HostKeyAlias compute.$id
    ServerAliveInterval 30
    LocalForward $LOCAL_PORT 127.0.0.1:8080
$end
EOF
  echo "Wrote Host $HOST_ALIAS ($ip) to $SSH_CONFIG"
}

case "${1:-}" in
  ssh-config) ssh_config ;;
  status)
    echo "$INSTANCE: $(describe status)"
    ssh -o ClearAllForwardings=yes "$HOST_ALIAS" "cd $REMOTE_DIR && tools/poc/services.sh status" ;;
  start | stop | restart | models)
    ssh -o ClearAllForwardings=yes "$HOST_ALIAS" "cd $REMOTE_DIR && tools/poc/services.sh $1" ;;
  autostart)
    case "${2:-}" in
      on)
        # shellcheck disable=SC2016  # expanded on the machine
        ssh -o ClearAllForwardings=yes "$HOST_ALIAS" "cd $REMOTE_DIR && sed -e \"s|ROOT|\$PWD|g\" -e \"s|USER|\$(id -un)|g\" tools/poc/vp-studio.service | sudo tee /etc/systemd/system/vp-studio.service >/dev/null && sudo systemctl daemon-reload && sudo systemctl enable vp-studio.service && echo 'The services now start, with the models preloading, at every boot.'" ;;
      off)
        ssh -o ClearAllForwardings=yes "$HOST_ALIAS" "sudo systemctl disable vp-studio.service && echo 'The services no longer start at boot.'" ;;
      *) echo "usage: $0 autostart on|off" >&2; exit 2 ;;
    esac ;;
  push)
    rsync -a --info=stats1 -e "ssh -o ClearAllForwardings=yes" \
      --exclude node_modules --exclude .venv --exclude .git --exclude .ruff_cache \
      --exclude __pycache__ --exclude .pytest_cache --exclude /var --exclude /docs \
      --exclude /frontend/dist --exclude /samples --exclude /models \
      "$ROOT/" "$HOST_ALIAS:$REMOTE_DIR/"
    echo "Code copied. Run: tools/poc/machine.sh restart" ;;
  push-samples)
    rsync -a --partial --info=progress2 -e "ssh -o ClearAllForwardings=yes" \
      "$ROOT/samples/POC_Bekasi/" "$HOST_ALIAS:$REMOTE_DIR/samples/POC_Bekasi/" ;;
  publish)
    ssh -t -o ClearAllForwardings=yes "$HOST_ALIAS" "$REMOTE_DIR/tools/poc/set_password.sh" ;;
  unpublish)
    ssh -o ClearAllForwardings=yes "$HOST_ALIAS" "$REMOTE_DIR/tools/poc/set_password.sh --remove" ;;
  open)
    echo "The app is at http://localhost:$LOCAL_PORT while this runs. Ctrl+C to close."
    ssh -N -o ExitOnForwardFailure=yes "$HOST_ALIAS" ;;
  *) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
