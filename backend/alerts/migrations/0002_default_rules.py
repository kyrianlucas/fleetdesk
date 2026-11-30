"""
A "data migration": instead of changing tables, it adds starting data.
Every new FleetDesk install gets these two sensible rules. Admins can edit
or switch them off later.
"""
from django.db import migrations

DEFAULT_RULES = [
    {
        "name": "Disk almost full",
        "description": (
            "Check for large downloads, old user profiles and the recycle bin. "
            "Run Disk Cleanup (Windows) or check ~/Downloads (macOS/Linux)."
        ),
        "metric": "disk_percent",
        "threshold": 90,
        "sustained_minutes": 0,
        "priority": "p2",
        "category": "hardware",
        "auto_resolve": True,
    },
    {
        "name": "Device offline for 24 hours",
        "description": (
            "Check whether the device is switched off, lost, or has a broken agent. "
            "Ask the assigned user first."
        ),
        "metric": "offline_hours",
        "threshold": 24,
        "sustained_minutes": 0,
        "priority": "p3",
        "category": "hardware",
        "auto_resolve": True,
    },
]


def add_default_rules(apps, schema_editor):
    AlertRule = apps.get_model("alerts", "AlertRule")
    for rule in DEFAULT_RULES:
        AlertRule.objects.get_or_create(name=rule["name"], defaults=rule)


def remove_default_rules(apps, schema_editor):
    AlertRule = apps.get_model("alerts", "AlertRule")
    AlertRule.objects.filter(name__in=[r["name"] for r in DEFAULT_RULES]).delete()


class Migration(migrations.Migration):
    dependencies = [("alerts", "0001_initial")]

    operations = [migrations.RunPython(add_default_rules, remove_default_rules)]
