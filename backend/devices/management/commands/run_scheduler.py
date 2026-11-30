"""
python manage.py run_scheduler          # loop forever (the `scheduler` container)
python manage.py run_scheduler --once   # one round, then exit (handy for testing or cron)

A deliberately simple scheduler: a loop with a sleep. For a small IT team
that's plenty. A bigger system might use Celery Beat instead.
"""
import logging
import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from alerts.engine import run_alert_rules
from devices.tasks import check_offline_devices

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Run FleetDesk's periodic jobs (offline detection, automatic tickets)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run one round and exit")
        parser.add_argument("--interval", type=int, help="Seconds between rounds")

    def handle(self, *args, once=False, interval=None, **options):
        interval = interval or settings.SCHEDULER_INTERVAL_SECONDS
        if not once:
            self.stdout.write(f"Scheduler started: running jobs every {interval}s")
        while True:
            self.run_jobs()
            if once:
                return
            time.sleep(interval)

    def run_jobs(self):
        # Each job is protected separately: if one fails (e.g. database
        # restarting), the others still run, and the scheduler keeps going.
        for job in (self.job_offline_devices, self.job_alert_rules):
            try:
                job()
            except Exception:
                log.exception("Scheduler job %s failed; will retry next round", job.__name__)
        close_old_connections()  # don't hold on to dead database connections

    def job_offline_devices(self):
        changed = check_offline_devices()
        if changed:
            names = ", ".join(d.hostname for d in changed)
            self.stdout.write(f"Status changed for {len(changed)} device(s): {names}")

    def job_alert_rules(self):
        result = run_alert_rules()
        for incident in result.opened:
            self.stdout.write(
                f"Opened {incident.ticket.reference}: {incident.rule} on {incident.device}"
            )
        for incident in result.cleared:
            self.stdout.write(f"Cleared: {incident.rule} on {incident.device}")
