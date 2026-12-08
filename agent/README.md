# FleetDesk agent

A small Python program that runs on each computer (Windows, macOS or Linux) and
reports its health to the FleetDesk server every 30 seconds. It reports:
CPU %, RAM %, disk %, uptime, OS version and the logged-in user.

## Install

```powershell
cd agent
python -m venv .venv
.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

## Use

See what the agent would send (sends nothing):

```powershell
fleetdesk-agent --print
```

First run: enroll with a token an admin created in FleetDesk:

```powershell
$env:FLEETDESK_ENROLLMENT_TOKEN = "fde_..."
fleetdesk-agent --server http://localhost:8000
```

After enrolling, the device key is saved (on Windows in
`%LOCALAPPDATA%\FleetDesk\agent-state.json`) and the token is no longer needed.

| Exit code | Meaning |
|---|---|
| 0 | OK (or stopped with Ctrl+C) |
| 1 | `--once` run failed with a temporary problem (e.g. server down) |
| 2 | Needs a human: bad enrollment token, revoked device key, damaged state file |

## Run it as a background service

For real use, install it as a service that starts at boot (Windows scheduled task as
SYSTEM, launchd on macOS, systemd on Linux). See **[docs/deploy-agent.md](../docs/deploy-agent.md)**;
the installers live in [`packaging/`](packaging/). Options they use:

| Option | What it does |
|---|---|
| `--config FILE` | Read `server_url` and `enrollment_token` from a JSON file; the token is deleted from it after enrolling |
| `--log-file FILE` | Also log to a file (rotated at 1 MB, 3 old copies kept) |
| `--service` | A revoked key or bad token ends the agent with exit code 0, so the service manager doesn't restart it every minute; it tries again after the next reboot |

Build the stand-alone Windows exe (no Python needed on the PCs):

```powershell
pip install -e ".[build]"
.\packaging\windows\build-exe.ps1   # creates dist\fleetdesk-agent.exe
```

## Security checks

About once an hour the agent also answers the questions an IT team asks about
every school computer. Anything it can't check is reported as unknown, never
as a problem.

| Check | Windows | macOS | Linux |
|---|---|---|---|
| Antivirus on, definitions up to date | Windows Security Center (any antivirus, not just Defender) | unknown | unknown |
| Firewall on | `Get-NetFirewallProfile` | Application Firewall | unknown |
| Disk encrypted | BitLocker (no admin rights needed) | FileVault | LUKS (`lsblk`) |
| Restart needed for updates | registry | unknown | `/var/run/reboot-required` |
| Days since last update | `Get-HotFix` | unknown | apt history |

Preview them with `fleetdesk-agent --print`.

## Simulator (for demos)

The same package includes `fleetdesk-simulate`, which pretends to be up to 50
computers (a library, two labs, teacher laptops, Macs, servers), some with
realistic problems. It uses the real enrollment/check-in API.

```powershell
fleetdesk-simulate --server http://localhost:8000 --token fde_... --count 50
```

Device keys are saved to `fleetdesk-sim-state.json` so the next run reuses the
same devices. Use `--fresh` after resetting the server's database.

## Test

```powershell
pytest
ruff check .
```
