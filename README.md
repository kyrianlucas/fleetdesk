# FleetDesk

**A lightweight IT helpdesk with real-time device health monitoring, built for a small IT team, such as a school district.**

[![CI](https://github.com/kyrianlucas/fleetdesk/actions/workflows/ci.yml/badge.svg)](https://github.com/kyrianlucas/fleetdesk/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3-4FC08D?logo=vuedotjs&logoColor=white)
![Tests](https://img.shields.io/badge/tests-456-brightgreen)

A small Python agent on every computer reports its health every 30 seconds. A live dashboard shows each device as **green, yellow or red**. When something goes wrong (a disk almost full, a computer offline for a day) FleetDesk **opens a helpdesk ticket by itself**. Teachers and staff can report problems too, even by scanning the **QR code label** on a computer.

![The live dashboard: 50 simulated school computers, tiles updating as check-ins arrive](docs/screenshots/dashboard.gif)

*The live dashboard with 50 simulated school computers. Each tile flashes when its device checks in.*

---

## The problem

A school's IT team is usually two or three people looking after hundreds of computers in classrooms, labs and offices. In practice:

- **They hear about problems last.** A lab PC's disk fills up and nobody tells IT until a lesson is ruined.
- **Helpdesk tools and monitoring tools are separate.** When a teacher says "the PC in room 12 is slow", the technician has to go and look, because the ticket says nothing about the computer itself.
- **Inventory lives in a spreadsheet** that is never up to date: which laptop is where, who has it, when its warranty ends.

FleetDesk joins the three together. Monitoring feeds the helpdesk, every ticket carries the health of the device it is about, and the devices fill in their own inventory details.

## Features

**Monitoring**
- Cross-platform **Python agent** (Windows, macOS, Linux) using `psutil`: CPU, RAM, disk, uptime, OS version, logged-in user, plus manufacturer, model and serial number.
- **Live dashboard** over WebSockets (Django Channels + Redis). Every check-in updates the screen instantly, with no refreshing.
- **Green / yellow / red** status with plain-English reasons (*"Disk 94% full (red at 90%)"*). The thresholds can be changed in `.env`.
- **Offline detection**: a scheduler turns devices red when they stop checking in.
- **Health history chart** (1 hour / 24 hours / 7 days) on each device's page. Health reports older than 30 days are deleted every hour (configurable), so the database doesn't grow forever; each device's latest report and every ticket's frozen copy are always kept.
- **Security checks** about once an hour: antivirus on and up to date, firewall, disk encryption (BitLocker / FileVault / LUKS), restart needed for updates, days since the last update. Antivirus is read from Windows Security Center, so a third-party antivirus isn't mistaken for "Defender off", and anything that can't be checked shows as *unknown*, never as a problem.

**Automatic tickets**
- **Alert rules** such as *"disk ≥ 90%"* or *"offline for 24 hours"*. Five are built in (disk almost full, offline for a day, **antivirus off → P1**, disk not encrypted, no updates for 30 days), and admins can add more, e.g. *"CPU ≥ 95% for 15 minutes"*.
- **No duplicates**: one problem means one ticket, however often the rule is checked. A database constraint guarantees it.
- **Auto-resolve**: when the problem goes away, the ticket is resolved with a comment.

**Helpdesk**
- Tickets with **priority, status, category, assignee, comments** and a full **change history**.
- **SLA timer** per priority (P1 = 4 h … P4 = 72 h) showing *on track / at risk / breached*. **On hold pauses the clock.**
- A ticket linked to a device **freezes a copy of its health** at that moment.
- **Internal notes** that only IT staff can see.
- A **queue** for technicians: *assigned to me*, *unassigned*, *SLA breached*, search by `FD-00042`.

**Asset management**
- Model, serial number, asset tag, location, assigned user, purchase date, **warranty end** (with an "expiring within 90 days" report).
- **Printable QR code labels** (A4 sheets, 3 × 7). Scanning one opens the device's page. Technicians see everything, and teachers see a **"Report a problem with this device"** button.

**Roles**

| | End user (teacher) | Technician | Admin |
|---|:---:|:---:|:---:|
| Report problems, follow own tickets | ✅ | ✅ | ✅ |
| See the dashboard, all tickets and devices | | ✅ | ✅ |
| Assign tickets, change status/priority, internal notes | | ✅ | ✅ |
| Edit asset details, print labels | | ✅ | ✅ |
| Enrollment tokens, alert rules, revoke devices, manage users | | | ✅ |

## Screenshots

Taken automatically with a real browser by [`frontend/scripts/screenshots.mjs`](frontend/scripts/screenshots.mjs), using the demo data.

| Live dashboard | Device page |
|---|---|
| ![Dashboard: problems first, each status shown as colour and text](docs/screenshots/dashboard.png) | ![Device page: health right now, health history chart, tickets, asset details and QR code](docs/screenshots/device.png) |
| Problems sorted first, every colour also written as text | Health history, the device's tickets, asset details, its QR code |

| Helpdesk queue | Ticket |
|---|---|
| ![Helpdesk queue with SLA countdowns and automatic tickets](docs/screenshots/queue.png) | ![Ticket with frozen device health, internal note and history](docs/screenshots/ticket.png) |
| Most urgent first, live SLA countdowns, `auto` tickets from monitoring | The device's health when reported, an internal note, the full history |

| QR scan page (teacher's phone) | Printable QR labels |
|---|---|
| ![QR scan page on a phone with a Report a problem button](docs/screenshots/scan.png) | ![A sheet of QR code labels](docs/screenshots/labels.png) |
| What a teacher sees after scanning a label | A4 label sheet, generated by the server |

| Dark theme | Sign-in page |
|---|---|
| ![The dashboard in the dark theme](docs/screenshots/dashboard-dark.png) | ![Sign-in page](docs/screenshots/login.png) |
| Follows the computer's setting; the sun/moon button switches and remembers | What everyone sees first |

## Architecture

```mermaid
flowchart LR
    subgraph computers["School computers"]
        agent["FleetDesk agent<br/>Python + psutil"]
    end

    subgraph server["Server (Docker Compose)"]
        api["Django + DRF<br/>REST API (ASGI)"]
        ws["Django Channels<br/>/ws/dashboard/"]
        scheduler["Scheduler<br/>offline check + alert rules"]
        db[("PostgreSQL")]
        redis[("Redis")]
    end

    web["Vue 3 web app<br/>dashboard, tickets, devices"]
    people(["IT staff and teachers"])

    agent -- "enroll once, then check in<br/>every 30 s with a device key" --> api
    api --> db
    scheduler --> db
    api -- "device updated" --> redis
    scheduler -- "device updated" --> redis
    redis --> ws
    ws -- "live updates" --> web
    web -- "REST + JWT" --> api
    people --> web
```

**How a health report travels:** the agent sends a check-in → Django saves it and recalculates the device's colour → it publishes an update to Redis → Channels pushes it to every open dashboard. Separately, the scheduler runs every minute: it turns silent devices red and runs the alert rules, which open or resolve tickets.

### Security design

- **Each device has its own key.** An admin creates a short-lived **enrollment token**. A new computer trades it once for a unique **device key**, which it sends with every check-in. A stolen laptop can be revoked on its own, without touching the other devices.
- **Secrets are stored hashed** (SHA-256), never in plain text, and shown only once. Keys have prefixes (`fde_`, `fdd_`) so leaked ones are easy to spot.
- **Short-lived JWTs** for people (15-minute access tokens, rotating refresh tokens). The WebSocket receives its token in the **first message**, not in the URL, so it never ends up in server logs.
- **Rate limits** on login (10/min), enrollment (per IP) and check-ins (per device).
- **Least privilege**: new users are end users. End users get `404`, not `403`, for other people's tickets, so ticket numbers can't be probed.
- **Origin check** on the WebSocket (prevents cross-site WebSocket hijacking), and a login redirect that only follows in-app paths (no open redirect).
- **Secrets live in `.env`**, which git ignores. [`.env.example`](.env.example) documents every setting.

## Tech stack

| Part | Technology |
|---|---|
| Agent | Python 3.11+, `psutil`, `requests` |
| Backend | Django 5.2, Django REST Framework, Django Channels (Daphne/ASGI), SimpleJWT |
| Data | PostgreSQL 17, Redis 7 |
| Frontend | Vue 3, Vite, Vue Router, Pinia, plain CSS, hand-drawn SVG chart |
| QR codes | `segno` |
| Dev & CI | Docker Compose, pytest, Vitest, ruff, GitHub Actions (backend, frontend, agent on Windows, macOS and Linux) |

## Getting started

**You need:** Docker Desktop, Git, and (for the agent) Python 3.11+.

1. Get the code and create your settings file. Then open `.env` and set real values for `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD`:

```powershell
git clone https://github.com/kyrianlucas/fleetdesk.git
cd fleetdesk
Copy-Item .env.example .env
```

2. Start everything (PostgreSQL, Redis, Django, the scheduler and the web app):

```powershell
docker compose up -d --build
```

3. Create your admin account:

```powershell
docker compose exec backend python manage.py createsuperuser
```

4. Open the web app at **<http://localhost:5173>** and log in.

| Address | What |
|---|---|
| <http://localhost:5173> | Web app |
| <http://localhost:8000/api/> | REST API (browsable) |
| <http://localhost:8000/admin/> | Django admin |
| <http://localhost:8000/api/health/> | Health check (database + Redis) |

Port 8000 or 5173 already in use? Set `BACKEND_PORT` / `FRONTEND_PORT` in `.env`.

### Monitor a real computer

Create an enrollment token in the web app (or with the command below), then on the computer:

```powershell
docker compose exec backend python manage.py create_enrollment_token --name "My PC" --max-uses 1
```

```powershell
cd agent
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .
$env:FLEETDESK_ENROLLMENT_TOKEN = "fde_PASTE_TOKEN_HERE"
fleetdesk-agent --server http://localhost:8000
```

More in [agent/README.md](agent/README.md) (exit codes, `--print` to preview the data, where the key is stored).

### Deploy the agent to a whole school

For real use, the agent runs as a **background service** that starts at boot as SYSTEM/root and is restarted if it crashes. On Windows it's a single **`fleetdesk-agent.exe` (no Python needed)**, installed by a script that works with **Intune** and **Group Policy**; on macOS and Linux it's a **launchd** / **systemd** service. The config, device key and logs live in a folder only administrators can read, and the enrollment token is deleted once it has been used. Every push tests the real installers on fresh Windows, macOS and Linux machines.

Step-by-step guide: **[docs/deploy-agent.md](docs/deploy-agent.md)**.

### Demo: 50 simulated devices

To see a busy dashboard without 50 real computers, start the simulator. It uses the **real** enrollment and check-in API, exactly like the agent.

1. Create an enrollment token for 50 devices and copy it:

```powershell
docker compose exec backend python manage.py create_enrollment_token --name "Demo fleet" --max-uses 50 --quiet
```

2. Start the simulator with that token. Enrolling 50 devices takes about a minute, because the server rate-limits enrollments:

```powershell
$env:DEMO_ENROLLMENT_TOKEN = "fde_PASTE_TOKEN_HERE"; docker compose --profile demo up -d simulator
```

3. Fill in demo inventory details (locations, asset tags, warranties, teachers):

```powershell
docker compose exec backend python manage.py demo_assets
```

About 35 devices are healthy. The others show the kinds of problems IT teams really see: a full disk, a filling disk, a RAM hog, a stuck CPU, flaky Wi-Fi, an unplugged PC, antivirus switched off, an unencrypted laptop, missed updates and pending restarts. The serious ones get automatic tickets.

For a realistic helpdesk too, create some demo tickets (after the devices have checked in for a minute):

```powershell
docker compose exec backend python manage.py demo_tickets --technician YOUR_ADMIN_NAME
```

The screenshots above were taken this way, by [a script](docs/screenshots/README.md).

Stop the simulator with `docker compose --profile demo stop simulator`.

## Running the tests

| Part | Tests | Command |
|---|---|---|
| Backend | 254 | `docker compose run --rm backend pytest` |
| Frontend | 100 | `cd frontend; npm install; npm test` |
| Agent + simulator | 102 | `cd agent; pip install -e ".[dev]"; pytest` |

Every push runs all of them on GitHub Actions, including the agent on **Windows, macOS and Linux**. The tests use fake clocks, fake servers, a fake WebSocket and fake `psutil` data, so they are fast and give the same result every time. A few deliberately use the real machine, to prove the agent really works on each OS.

## API overview

| Endpoint | Who | What |
|---|---|---|
| `POST /api/auth/token/`, `…/refresh/`, `GET /api/auth/me/` | everyone | JWT login, refresh, current user |
| `POST /api/agent/enroll/` | agent + enrollment token | Get a device key |
| `POST /api/agent/checkin/` | agent + device key | Send a health report |
| `/api/devices/` (+ `summary/`, `labels/`, `<id>/snapshots/`, `<id>/qr/`, `<id>/revoke/`) | technicians | Devices, assets, history, QR labels |
| `/api/devices/mine/`, `/api/devices/<id>/scan/` | any logged-in user | My devices, QR scan info |
| `/api/tickets/` (+ `<id>/comments/`) | everyone (own tickets) / technicians (all) | Helpdesk |
| `/api/enrollment-tokens/`, `/api/users/` (write), `/api/alert-rules/` (write) | admins | Administration |
| `ws://…/ws/dashboard/` | technicians | Live device updates |
| `GET /api/health/` | public | Health check for monitoring |

The ticket and device lists come in pages: `?page=2&page_size=50` (at most 200 per page), answered as `{count, next, previous, results}`.

## Project structure

```
fleetdesk/
├── agent/              Python agent + 50-device simulator (pip package: fleetdesk-agent)
├── backend/
│   ├── config/         Django settings, URLs, ASGI (HTTP + WebSocket routing)
│   ├── accounts/       Users, roles, JWT login
│   ├── devices/        Devices, enrollment, check-ins, health rules, WebSocket, scheduler, QR labels
│   ├── tickets/        Helpdesk tickets, SLA timer, comments, history
│   └── alerts/         Alert rules and automatic tickets
├── frontend/           Vue 3 web app
├── docker-compose.yml  db, redis, backend, scheduler, frontend (+ simulator in the "demo" profile)
└── .github/workflows/  CI
```

## How it was built

The project was built in small phases, one commit each: skeleton → users and roles → devices and enrollment → agent → live dashboard → helpdesk → automatic tickets → assets and QR labels → web app → simulator. Each phase came with its own tests and a manual check in a real browser. Those browser checks found bugs that the unit tests had missed, for example a QR image that browsers wouldn't display and a server error for deleted users. Each one got a test before it was fixed.

## What I'd build next

- **Production deployment:** HTTPS behind a reverse proxy (e.g. Caddy), `DEBUG=False`, a static build of the web app, several ASGI workers. The agent must only ever talk to the server over HTTPS.
- **Signed installers:** an MSI for Windows (code-signed, so SmartScreen and antivirus trust it) and a signed `.pkg` for macOS that bundles Python, so Macs don't need Python installed.
- **Safer browser sessions:** keep the refresh token in an **httpOnly cookie** instead of `sessionStorage`. That protects it from malicious scripts, and new tabs would stay logged in.
- **Sign in with the school's accounts** (Microsoft Entra ID or Google Workspace) instead of separate passwords.
- **Notifications:** email or Teams messages for P1 tickets and SLA breaches.
- **Business-hours SLAs:** the SLA clock currently counts 24/7. Schools usually measure school hours.
- **Scaling the scheduler:** move background jobs to Celery Beat once one scheduler process isn't enough.
- **CSV import/export** of the inventory, plus assets without an agent (printers, projectors).
- **A paged live dashboard:** the dashboard's WebSocket still sends every device at once, which is fine for hundreds of devices but not tens of thousands.
- **Asset history** (who had this laptop, when it moved rooms) and a proper re-enrollment flow for reinstalled computers.
- **Live ticket updates** over the same WebSocket, and editing alert rules in the web app (today: API and Django admin).
