# Deploying the agent to a whole school

This guide is for installing the FleetDesk agent on many computers at once. For
one computer, run the installer by hand (see the end of each section).

In every case the agent ends up as a **background service** that:

- runs as **SYSTEM / root**, so it works before anyone logs in and some security
  checks (like BitLocker) have the rights they need;
- **starts at boot** and is **restarted if it crashes**;
- keeps its config, device key and log in a folder **only administrators can read**;
- deletes the enrollment token from its config file as soon as it has enrolled.

## Before you start: the enrollment token

The token lets a computer join FleetDesk, so treat it like a password during the rollout:

1. In FleetDesk, create a token **just for this rollout**: limit its **uses** to the
   number of computers (e.g. 120) and its **lifetime** to the rollout (e.g. 3 days):

   ```powershell
   docker compose exec backend python manage.py create_enrollment_token --name "Spring rollout: Lab 1 and 2" --max-uses 120 --days 3
   ```

2. Deployment tools store the install command (and so the token) where other admins,
   and sometimes users, can read it. That's why the token is short-lived and limited.
3. When the rollout is done, **revoke the token** in FleetDesk. Enrolled computers
   are not affected: they use their own device keys from then on.

Always use an **https://** server address: the device key travels with every check-in.

## Windows

You need two files, from the CI build (the `fleetdesk-agent-windows` download on
the GitHub Actions run) or built yourself with `agent\packaging\windows\build-exe.ps1`:

- `fleetdesk-agent.exe`: the agent, no Python needed
- `install-agent.ps1` (and `uninstall-agent.ps1`), from `agent\packaging\windows\`

The installer copies the exe to `C:\Program Files\FleetDesk\`, keeps its data in
`C:\ProgramData\FleetDesk\` (SYSTEM and Administrators only) and registers the
scheduled task **FleetDesk Agent**. Running it again updates the agent; an enrolled
computer keeps its key. Exit code 0 means installed, 1 means it failed.

### With Intune (Win32 app)

1. Put `fleetdesk-agent.exe`, `install-agent.ps1` and `uninstall-agent.ps1` in one folder.
2. Package it with Microsoft's
   [Win32 Content Prep Tool](https://github.com/microsoft/Microsoft-Win32-Content-Prep-Tool):
   `IntuneWinAppUtil.exe -c <folder> -s install-agent.ps1 -o <output folder>`
3. Add a **Windows app (Win32)** in Intune with the `.intunewin` file:

   | Setting | Value |
   |---|---|
   | Install command | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-agent.ps1 -Server https://fleetdesk.school.org -Token fde_...` |
   | Uninstall command | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\uninstall-agent.ps1` |
   | Install behavior | System |
   | Return codes | 0 = Success, 1 = Failed |
   | Detection rule | File exists: `C:\Program Files\FleetDesk\fleetdesk-agent.exe` |

4. Assign it to a **device group** (e.g. "Lab PCs"), not a user group.

### With Group Policy (on-premises Active Directory)

1. Copy the three files to a share every computer can read, e.g.
   `\\school.local\NETLOGON\FleetDesk\` (computer accounts need **read** access).
2. In a GPO linked to the computers' OU:
   **Computer Configuration → Policies → Windows Settings → Scripts → Startup**,
   tab **PowerShell Scripts**, add `install-agent.ps1` with parameters:
   `-Server https://fleetdesk.school.org -Token fde_... -ExePath \\school.local\NETLOGON\FleetDesk\fleetdesk-agent.exe`
3. Computers install the agent at their next restart. Re-running at every start-up is
   harmless (it just refreshes the install), and computers keep their keys.

Note: GPO scripts on SYSVOL/NETLOGON are readable by all domain users, which is
another reason for a limited, short-lived token that you revoke after the rollout.

### By hand (one PC, as administrator)

```powershell
.\install-agent.ps1 -Server https://fleetdesk.school.org -Token fde_...
Get-Content C:\ProgramData\FleetDesk\agent.log -Tail 20     # see what it's doing
```

## macOS and Linux

The installer needs **Python 3.11 or newer** on the computer. It creates a private
Python environment for the agent and registers it with **launchd** (macOS,
`/Library/LaunchDaemons/org.fleetdesk.agent.plist`) or **systemd** (Linux,
`fleetdesk-agent.service`).

Copy the whole `agent` folder to the computer (or to your deployment tool), then:

```bash
sudo FLEETDESK_ENROLLMENT_TOKEN=fde_... ./agent/packaging/unix/install-agent.sh --server https://fleetdesk.school.org
```

- **macOS with an MDM** (Jamf, Kandji, Mosyle...): run that command in a policy
  script that runs as root, with the `agent` folder delivered by the same policy.
- **Linux with Ansible** (or similar): copy the folder, then run the command with
  `become: true`; it's safe to run on every play.

Where things are:

| | Linux | macOS |
|---|---|---|
| Config (root only) | `/etc/fleetdesk/agent.json` | `/Library/FleetDesk/agent.json` |
| Device key (root only) | `/var/lib/fleetdesk/` | `/Library/FleetDesk/state/` |
| Log | `/var/log/fleetdesk/agent.log` | `/Library/FleetDesk/agent.log` |
| Service status | `systemctl status fleetdesk-agent` | `sudo launchctl print system/org.fleetdesk.agent` |

## Removing the agent

Windows: `uninstall-agent.ps1` (add `-RemoveData` to delete the key and logs too).
macOS/Linux: `sudo ./agent/packaging/unix/uninstall-agent.sh` (or `--remove-data`).

**Retiring or losing a computer? Also revoke it in FleetDesk.** Uninstalling stops the
reports, but only revoking makes its device key useless.

## How this is tested

Every push to GitHub runs the real installers on fresh Windows, macOS and Linux
machines: install, check the service is running with the right permissions and is
logging, refuse a second install without a token, update, uninstall, and check that
nothing is left behind. See the `install-windows` and `install-unix` jobs in
[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) and the `test-install`
scripts in `agent/packaging/`.
