"""
python manage.py demo_tickets --technician sam

For the DEMO only (after the simulator and demo_assets): create a handful of
realistic tickets from the demo teachers, at different stages (new, being
worked on, on hold, resolved, one overdue P1), so the helpdesk pages and the
README screenshots have something real-looking to show.

Running it twice does not create duplicates.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from devices.models import Device
from tickets import services, sla
from tickets.models import Ticket

# title, requester, device hostname, category, priority, hours ago, what happens next
DEMO_TICKETS = [
    ("Laptop very slow since Monday", "dana.jones", "TCH-LAPTOP-01", "hardware", "p3", 3,
     "on_hold"),
    ("Whole Lab 1 keeps dropping off the Wi-Fi", "j.okafor", None, "network", "p1", 6, "open"),
    ("Can't log in to the art room Mac", "m.garcia", "ART-MAC-02", "account", "p2", 1, "open"),
    ("Projector in the library shows no picture", "s.patel", None, "hardware", "p2", 0.5, "new"),
    ("Please install GeoGebra on the Lab 2 PCs", "t.nguyen", None, "software", "p4", 26, "new"),
    ("Printer jam in the staff room", "r.silva", None, "hardware", "p4", 30, "resolved"),
]


class Command(BaseCommand):
    help = "Create realistic demo helpdesk tickets (run demo_assets first)."

    def add_arguments(self, parser):
        parser.add_argument("--technician", required=True,
                            help="Username of the technician who works on the tickets")

    @transaction.atomic
    def handle(self, *args, technician, **options):
        tech = User.objects.filter(username=technician).first()
        if tech is None or not tech.is_technician:
            raise CommandError(f"'{technician}' is not an existing technician or admin.")

        created = 0
        for title, requester_name, hostname, category, priority, hours_ago, outcome in DEMO_TICKETS:
            if Ticket.objects.filter(title=title).exists():
                continue  # already there: don't duplicate
            requester = User.objects.filter(username=requester_name).first()
            if requester is None:
                raise CommandError(
                    f"Demo user '{requester_name}' is missing: run demo_assets first."
                )
            device = Device.objects.filter(hostname=hostname).first() if hostname else None
            if device is not None and device.last_seen_at is None:
                # Otherwise the ticket would freeze a useless "never checked in" snapshot.
                raise CommandError(
                    f"{hostname} hasn't checked in yet. Wait a minute after starting the "
                    "simulator, then run this again."
                )

            ticket = services.create_ticket(
                title=title, requester=requester, device=device, category=category,
                priority=priority, description=self._description(title),
            )
            # Pretend it was reported a while ago (keeps the SLA due time consistent).
            created_at = timezone.now() - timedelta(hours=hours_ago)
            snapshot = ticket.device_snapshot
            if snapshot:  # the frozen health was "captured" when the ticket was reported
                snapshot["captured_at"] = created_at.isoformat()
            Ticket.objects.filter(pk=ticket.pk).update(
                created_at=created_at, sla_due_at=sla.compute_due(created_at, priority),
                device_snapshot=snapshot,
            )
            ticket.refresh_from_db()
            self._play_out(ticket, tech, requester, outcome)
            # The technician "replied" 15 minutes after the report, not just now.
            handled_at = created_at + timedelta(minutes=15)
            ticket.events.filter(field="created").update(created_at=created_at)
            ticket.events.exclude(field="created").update(created_at=handled_at)
            ticket.comments.update(created_at=handled_at)
            created += 1

        self.stdout.write(f"Created {created} demo ticket(s).")

    def _play_out(self, ticket, tech, requester, outcome):
        if outcome == "new":
            return
        services.update_ticket(ticket, actor=tech, assignee=tech)  # -> open
        if ticket.device_id:
            services.add_comment(
                ticket, author=tech, internal=True,
                body="Checked the device page: nothing obviously wrong right now. "
                     "Will look at it in person.",
            )
        if outcome == "on_hold":
            services.add_comment(
                ticket, author=tech,
                body="Hi! Could you leave the laptop switched on after school today? "
                     "I'll take a look then.",
            )
            services.update_ticket(ticket, actor=tech, status=Ticket.Status.ON_HOLD)
        elif outcome == "resolved":
            services.add_comment(
                ticket, author=tech, body="Cleared the jam and replaced the roller."
            )
            services.update_ticket(ticket, actor=tech, status=Ticket.Status.RESOLVED)

    @staticmethod
    def _description(title):
        return {
            "Laptop very slow since Monday":
                "It takes about 10 minutes to start and Chrome freezes during lessons.",
            "Whole Lab 1 keeps dropping off the Wi-Fi":
                "Every few minutes all the PCs lose the internet. Students can't save work.",
        }.get(title, "")
