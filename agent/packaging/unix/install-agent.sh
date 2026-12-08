#!/usr/bin/env bash
# Installs the FleetDesk agent as a background service on Linux (systemd) or macOS (launchd).
#
#   sudo FLEETDESK_ENROLLMENT_TOKEN=fde_... ./install-agent.sh --server https://fleetdesk.school.org
#
# Options:
#   --server URL     FleetDesk server address (required)
#   --token TOKEN    enrollment token (prefer the FLEETDESK_ENROLLMENT_TOKEN variable:
#                    command-line arguments are visible to other users in `ps`)
#   --source PATH    what to pip-install: the agent folder or a .whl
#                    (default: the agent folder this script lives in)
#
# Needs Python 3.11+ (python3). Safe to run again to update: the device keeps its key.
set -euo pipefail

SERVER=""
TOKEN="${FLEETDESK_ENROLLMENT_TOKEN:-}"
SOURCE="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$(cd "$(dirname "$0")/.." && pwd)"   # the packaging folder

while [ $# -gt 0 ]; do
  case "$1" in
    --server) SERVER="$2"; shift 2 ;;
    --token) TOKEN="$2"; shift 2 ;;
    --source) SOURCE="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

say() { echo "[FleetDesk] $*"; }
fail() { echo "[FleetDesk] Install failed: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "run as root (sudo)."
case "$SERVER" in http://*|https://*) ;; *) fail "--server must start with https://";; esac
case "$SERVER" in http://*) echo "WARNING: plain http:// sends the device key unencrypted." >&2;; esac
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
  || fail "Python 3.11 or newer is needed (python3 --version)."

case "$(uname -s)" in
  Linux)
    ROOT=/opt/fleetdesk; CONFIG_DIR=/etc/fleetdesk; STATE_DIR=/var/lib/fleetdesk
    LOG_DIR=/var/log/fleetdesk ;;
  Darwin)
    ROOT=/Library/FleetDesk; CONFIG_DIR=$ROOT; STATE_DIR=$ROOT/state; LOG_DIR=$ROOT ;;
  *) fail "unsupported system: $(uname -s)" ;;
esac
CONFIG="$CONFIG_DIR/agent.json"

if [ -z "$TOKEN" ] && [ ! -f "$STATE_DIR/agent-state.json" ]; then
  fail "this computer isn't enrolled yet: give an enrollment token."
fi

# 1. A private Python environment, so the agent's libraries never clash with others.
mkdir -p "$ROOT"
python3 -m venv "$ROOT/venv"
"$ROOT/venv/bin/pip" install --quiet --disable-pip-version-check --upgrade "$SOURCE"
say "Installed the agent into $ROOT/venv ($("$ROOT/venv/bin/fleetdesk-agent" --version))"

# 2. Private folders: the config and the device key are secrets (root only).
install -d -m 700 "$CONFIG_DIR" "$STATE_DIR"
install -d -m 750 "$LOG_DIR"

# 3. The config file, created with permissions 600 from the start.
#    Python writes it, so the token never appears in a command line.
( umask 077
  FD_SERVER="$SERVER" FD_TOKEN="$TOKEN" "$ROOT/venv/bin/python" - "$CONFIG" <<'PY'
import json, os, sys
config = {"server_url": os.environ["FD_SERVER"]}
if os.environ["FD_TOKEN"]:
    config["enrollment_token"] = os.environ["FD_TOKEN"]
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(config, f, indent=2)
PY
)
chmod 600 "$CONFIG"
say "Wrote $CONFIG"

# 4. Register and start the service.
if [ "$(uname -s)" = Linux ]; then
  install -m 644 "$HERE/linux/fleetdesk-agent.service" /etc/systemd/system/fleetdesk-agent.service
  systemctl daemon-reload
  systemctl enable --quiet fleetdesk-agent
  systemctl restart fleetdesk-agent
  say "Started the systemd service 'fleetdesk-agent' (logs: $LOG_DIR/agent.log)"
else
  PLIST=/Library/LaunchDaemons/org.fleetdesk.agent.plist
  launchctl bootout system "$PLIST" 2>/dev/null || true   # an older copy, if any
  install -m 644 -o root -g wheel "$HERE/macos/org.fleetdesk.agent.plist" "$PLIST"
  launchctl bootstrap system "$PLIST"
  launchctl enable system/org.fleetdesk.agent
  say "Started the launchd job 'org.fleetdesk.agent' (logs: $LOG_DIR/agent.log)"
fi
