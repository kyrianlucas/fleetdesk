#!/usr/bin/env bash
# Removes the FleetDesk agent service from Linux or macOS.
#
#   sudo ./uninstall-agent.sh                 # keep the device key (reinstalling re-uses it)
#   sudo ./uninstall-agent.sh --remove-data   # also delete the key, config and logs
#
# Retiring the computer? Also REVOKE the device in FleetDesk.
set -euo pipefail

REMOVE_DATA=0
[ "${1:-}" = "--remove-data" ] && REMOVE_DATA=1
[ "$(id -u)" -eq 0 ] || { echo "[FleetDesk] run as root (sudo)." >&2; exit 1; }

case "$(uname -s)" in
  Linux)
    systemctl disable --now --quiet fleetdesk-agent 2>/dev/null || true
    rm -f /etc/systemd/system/fleetdesk-agent.service
    systemctl daemon-reload
    rm -rf /opt/fleetdesk
    if [ "$REMOVE_DATA" -eq 1 ]; then rm -rf /etc/fleetdesk /var/lib/fleetdesk /var/log/fleetdesk; fi
    ;;
  Darwin)
    launchctl bootout system /Library/LaunchDaemons/org.fleetdesk.agent.plist 2>/dev/null || true
    rm -f /Library/LaunchDaemons/org.fleetdesk.agent.plist
    rm -rf /Library/FleetDesk/venv
    if [ "$REMOVE_DATA" -eq 1 ]; then rm -rf /Library/FleetDesk; fi
    ;;
esac
echo "[FleetDesk] Removed the agent service$([ "$REMOVE_DATA" -eq 1 ] && echo ' and its data')."
