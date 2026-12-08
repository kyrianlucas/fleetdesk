#!/usr/bin/env bash
# End-to-end test of install-agent.sh / uninstall-agent.sh on a real Linux or macOS machine.
# Used by CI (fresh GitHub VMs). Run it only in a throw-away test VM: it installs and
# removes the agent. Needs root:  sudo env "PATH=$PATH" ./test-install.sh
#
# The "server" is 127.0.0.1:9, where nothing listens, so the agent keeps logging
# "Cannot reach server" while we check that everything is in place.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SERVER=http://127.0.0.1:9

check() { local what="$1"; shift; if "$@"; then echo "  ok  $what"; else echo "FAILED: $what" >&2; exit 1; fi; }
wait_for() {
  local what="$1"; shift
  for _ in $(seq 1 60); do if "$@" 2>/dev/null; then echo "  ok  $what"; return; fi; sleep 1; done
  echo "FAILED (after 60s): $what" >&2; exit 1
}
perms() { if [ "$(uname -s)" = Darwin ]; then stat -f %Lp "$1"; else stat -c %a "$1"; fi; }

if [ "$(uname -s)" = Darwin ]; then
  CONFIG=/Library/FleetDesk/agent.json; STATE=/Library/FleetDesk/state; LOG=/Library/FleetDesk/agent.log
  # Not "launchctl ... | grep -q": with pipefail, grep -q stopping early can fail the pipe.
  is_running() { grep -q "state = running" <<<"$(launchctl print system/org.fleetdesk.agent)"; }
else
  CONFIG=/etc/fleetdesk/agent.json; STATE=/var/lib/fleetdesk; LOG=/var/log/fleetdesk/agent.log
  is_running() { systemctl is-active --quiet fleetdesk-agent; }
fi
logs_offline() { grep -q "Cannot reach server" "$LOG"; }
config_has_token() { grep -q '"enrollment_token": "fde_ci_test_token"' "$CONFIG"; }
not_running() { ! is_running; }

echo "== Install =="
FLEETDESK_ENROLLMENT_TOKEN=fde_ci_test_token bash "$HERE/install-agent.sh" --server "$SERVER"
wait_for "service is running" is_running
check "config is private (600)" [ "$(perms "$CONFIG")" = 600 ]
check "state folder is private (700)" [ "$(perms "$STATE")" = 700 ]
check "config holds the token (not enrolled yet)" config_has_token
wait_for "agent is running and logging" logs_offline

echo "== Install again without a token on an un-enrolled computer (must refuse) =="
check "refused" bash -c "! FLEETDESK_ENROLLMENT_TOKEN= bash '$HERE/install-agent.sh' --server $SERVER"

echo "== Update (install again with a token) =="
FLEETDESK_ENROLLMENT_TOKEN=fde_ci_test_token bash "$HERE/install-agent.sh" --server "$SERVER"
wait_for "running again after the update" is_running

echo "== Uninstall =="
bash "$HERE/uninstall-agent.sh" --remove-data
check "service stopped" not_running
check "config removed" [ ! -e "$CONFIG" ]
check "state removed" [ ! -e "$STATE" ]
echo "All install checks passed."
