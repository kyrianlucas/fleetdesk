# FleetDesk

A lightweight IT helpdesk with real-time device health monitoring, built for small IT teams (for example, a school district).

> 🚧 Work in progress. A full README with features, architecture and setup guide will come once the project is complete.

## Quick start (development)

```powershell
Copy-Item .env.example .env   # then edit .env and set real secrets
docker compose up --build
```

Then open <http://localhost:8000/api/health/> (or the port you set as `BACKEND_PORT`).

Create your first admin account:

```powershell
docker compose exec backend python manage.py createsuperuser
```

Log in through the API (returns an `access` and a `refresh` token):

```powershell
curl.exe -X POST http://localhost:8000/api/auth/token/ -H "Content-Type: application/json" -d '{\"username\":\"YOUR_NAME\",\"password\":\"YOUR_PASSWORD\"}'
```

Run the tests:

```powershell
docker compose run --rm backend pytest
```

## The agent

The agent in [`agent/`](agent/) runs on each computer and reports its health.
See [agent/README.md](agent/README.md) for install and usage.
