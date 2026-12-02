"""
python manage.py create_enrollment_token --name "Library rollout" --max-uses 50 --days 7

Prints a new enrollment token. Handy for scripts and for the demo simulator;
admins can also create tokens in the web app / API.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError

from devices.models import EnrollmentToken


class Command(BaseCommand):
    help = "Create an enrollment token and print it (it is shown only this once)."

    def add_arguments(self, parser):
        parser.add_argument("--name", default="Created from the command line")
        parser.add_argument("--max-uses", type=int, help="How many devices may use it")
        parser.add_argument("--days", type=int, default=7, help="Valid for this many days (1-90)")
        parser.add_argument("--quiet", action="store_true", help="Print only the token")

    def handle(self, *args, name, max_uses, days, quiet, **options):
        if not 1 <= days <= 90:
            raise CommandError("--days must be between 1 and 90.")
        if max_uses is not None and max_uses < 1:
            raise CommandError("--max-uses must be at least 1.")
        token, raw = EnrollmentToken.create_token(
            name=name, expires_in=timedelta(days=days), max_uses=max_uses
        )
        if quiet:
            self.stdout.write(raw)
            return
        uses = f"{max_uses} device(s)" if max_uses else "unlimited devices"
        expires = f"{token.expires_at:%Y-%m-%d}"
        self.stdout.write(f"Enrollment token '{name}' ({uses}, expires {expires}):")
        self.stdout.write(raw)
        self.stdout.write("Keep it safe: it is not stored and can't be shown again.")
