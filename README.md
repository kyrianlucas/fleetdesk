# FleetDesk

A lightweight IT helpdesk with real-time device health monitoring, built for small IT teams (for example, a school district).

> 🚧 Work in progress. A full README with features, architecture and setup guide will come once the project is complete.

## Quick start (development)

```powershell
Copy-Item .env.example .env   # then edit .env and set real secrets
docker compose up --build
```

This starts PostgreSQL, Redis, the Django backend, the scheduler and the Vue web app.

Create your first admin account:

```powershell
docker compose exec backend python manage.py createsuperuser
```

Then open the web app at <http://localhost:5173> and log in.
The API itself is at <http://localhost:8000/api/> (or the port you set as `BACKEND_PORT`).

Run the tests:

```powershell
docker compose run --rm backend pytest
```

```powershell
cd frontend; npm install; npm test
```

## Demo: 50 simulated devices

To see a busy dashboard without 50 real computers, start the simulator. It uses
the real enrollment and check-in API, exactly like the agent.

1. Create an enrollment token for 50 devices and copy it:

```powershell
docker compose exec backend python manage.py create_enrollment_token --name "Demo fleet" --max-uses 50 --quiet
```

2. Start the simulator with that token (enrolling 50 devices takes about a minute, because the server rate-limits enrollments):

```powershell
$env:DEMO_ENROLLMENT_TOKEN = "fde_PASTE_TOKEN_HERE"; docker compose --profile demo up -d simulator
```

3. Fill in demo inventory details (locations, asset tags, warranties, teachers):

```powershell
docker compose exec backend python manage.py demo_assets
```

Open the dashboard: about 40 devices are healthy and the rest show disk, CPU, RAM
and offline problems, with automatic tickets for the full disks. Stop it with
`docker compose --profile demo stop simulator`.

## The agent

The agent in [`agent/`](agent/) runs on each computer and reports its health.
See [agent/README.md](agent/README.md) for install and usage.
