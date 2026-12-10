#!/bin/bash
# Put the POC on the internet behind one shared name and password, or take it off again.
# Run this ON the POC machine, in a terminal: it asks for the password, and shows nothing
# of it. From a laptop: tools/poc/machine.sh publish
#
#   tools/poc/set_password.sh           set or change the password, and publish
#   tools/poc/set_password.sh --remove  take the app off the internet
#
# Publishing means: anyone with the address, the name and the password can use the app
# from their own machine, over HTTPS. The web server gets its certificate from Let's
# Encrypt by itself, which accepts Let's Encrypt's subscriber terms for this address.
# Only the password's hash is stored (var/caddy/users).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CADDY="$HOME/.local/opt/caddy/caddy"
USERS="$ROOT/var/caddy/users"
mkdir -p "$ROOT/var/caddy"

if [ "${1:-}" = "--remove" ]; then
  rm -f "$USERS"
  "$ROOT/tools/poc/services.sh" web
  exit 0
fi

read -r -p "Name people will type [poc]: " name
name="${name:-poc}"
case "$name" in
  *[!A-Za-z0-9._-]*)
    echo "Use letters, digits, dots, dashes or underscores for the name." >&2
    exit 2
    ;;
esac
echo "Now the password, twice. Choose a long one: it is all that protects the app."
hash="$("$CADDY" hash-password)"
umask 077
printf '%s %s\n' "$name" "$hash" > "$USERS"
"$ROOT/tools/poc/services.sh" web
