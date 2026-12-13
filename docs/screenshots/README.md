# Screenshots

These images are used by the main README. They are taken automatically with a
real browser (Playwright), so they can be refreshed whenever the design changes.

## Refreshing them

1. Start the demo: the simulator, `demo_assets`, and some history (see "Demo" in the main README).
   Let it run for 5-10 minutes so the health charts have data.
2. Create a technician login, give one demo teacher a password, and create the demo tickets:

```powershell
docker compose exec backend python manage.py createsuperuser
docker compose exec backend python manage.py changepassword dana.jones
docker compose exec backend python manage.py demo_tickets --technician YOUR_ADMIN_NAME
```

3. Take the screenshots:

```powershell
cd frontend
npx playwright install chromium
$env:STAFF_USER = "YOUR_ADMIN_NAME"; $env:STAFF_PASSWORD = "..."
$env:TEACHER_USER = "dana.jones"; $env:TEACHER_PASSWORD = "..."
$env:SCREENSHOT_DEVICE = "OFFICE-PC-02"   # optional: the device to show (default: first red one)
npm run screenshots
```

| File | Shows |
|---|---|
| `dashboard.gif` | The live dashboard for ~12 seconds (tiles flash on each check-in) |
| `login.png` | The sign-in page |
| `dashboard.png` | The dashboard with 50 devices, problems first, fleet health bar |
| `dashboard-dark.png` | The same dashboard in the dark theme |
| `device.png` | A red device: reasons, health history chart, tickets, asset details, QR |
| `queue.png` | The helpdesk queue with SLA countdowns and automatic tickets |
| `ticket.png` | A ticket with frozen device health, an internal note and history |
| `scan.png` | The QR scan page on a phone, as a teacher |
| `labels.png` | The printable QR label sheet |

Only demo data appears in these images: no real names, serial numbers or tokens.
