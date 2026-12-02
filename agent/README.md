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
