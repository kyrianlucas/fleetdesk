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

## The agent

The agent in [`agent/`](agent/) runs on each computer and reports its health.
See [agent/README.md](agent/README.md) for install and usage.
