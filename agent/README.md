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

## Test

```powershell
pytest
ruff check .
```
