# FleetDesk

A lightweight IT helpdesk with real-time device health monitoring, built for small IT teams (for example, a school district).

> 🚧 Work in progress. A full README with features, architecture and setup guide will come once the project is complete.

## Quick start (development)

```powershell
Copy-Item .env.example .env   # then edit .env and set real secrets
docker compose up --build
```

Then open <http://localhost:8000/api/health/>.

Run the tests:

```powershell
docker compose run --rm backend pytest
```
