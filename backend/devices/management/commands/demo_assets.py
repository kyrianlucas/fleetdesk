"""
python manage.py demo_assets

For the DEMO fleet only: fill in the inventory details an IT team would type
in by hand (location from the hostname, asset tag, purchase/warranty dates)
and assign the teacher laptops to some demo teachers.

Only touches devices that have no location yet, unless --force is given.
Demo teachers get NO usable password: they exist so names show up, not to log in.
"""
import random
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from devices.models import Device

LOCATIONS = {
    "LIB": "Library",
    "LAB1": "Computer Lab 1",
    "LAB2": "Computer Lab 2",
    "TCH": "Staff room",
    "ART": "Art room",
    "OFFICE": "Front office",
    "SRV": "Server closet",
}
TEACHERS = [
    ("dana.jones", "Dana", "Jones"),
    ("m.garcia", "Maria", "Garcia"),
    ("j.okafor", "James", "Okafor"),
    ("s.patel", "Sara", "Patel"),
    ("t.nguyen", "Tom", "Nguyen"),
    ("r.silva", "Rosa", "Silva"),
]


class Command(BaseCommand):
    help = "Fill in demo asset details (locations, tags, warranties) for simulated devices."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Overwrite existing details")
        parser.add_argument("--seed", type=int, default=7)

    @transaction.atomic
    def handle(self, *args, force, seed, **options):
        rng = random.Random(seed)
        teachers = [self._teacher(*t) for t in TEACHERS]
        today = date.today()

        devices = Device.objects.filter(is_active=True).order_by("hostname")
        if not force:
            devices = devices.filter(location="")
        next_tag = 1 + Device.objects.exclude(asset_tag="").count()

        updated = 0
        laptops = 0  # teacher laptops are handed out in order: 1st laptop -> 1st teacher
        for device in devices:
            prefix = device.hostname.split("-")[0]
            if prefix not in LOCATIONS:
                continue  # not a demo device: leave it alone
            device.location = LOCATIONS[prefix]
            if not device.asset_tag or force:
                device.asset_tag = f"SD-{next_tag:05d}"
                next_tag += 1
            bought = today - timedelta(days=rng.randint(200, 2000))  # 0.5 to 5.5 years ago
            device.purchase_date = bought
            device.warranty_expires = bought + timedelta(days=3 * 365)  # 3-year warranty
            if prefix == "TCH":
                device.assigned_to = teachers[laptops % len(teachers)]
                laptops += 1
            device.save()
            updated += 1

        self.stdout.write(f"Filled in asset details for {updated} demo device(s).")

    def _teacher(self, username, first, last):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"first_name": first, "last_name": last, "role": User.Role.END_USER},
        )
        if created:
            user.set_unusable_password()  # a name for the demo, not an account to log in with
            user.save()
        return user
