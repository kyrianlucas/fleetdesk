"""
Data migration: three built-in security rules for every FleetDesk install.
Admins can change or switch them off later.
"""
from django.db import migrations

SECURITY_RULES = [
    {
        "name": "Antivirus turned off",
        "description": (
            "Real-time antivirus protection is off. Check whether someone disabled it, "
            "whether the antivirus product expired, and scan the device."
        ),
        "metric": "antivirus_off",
        "threshold": 0,
        "priority": "p1",
        "category": "security",
        "auto_resolve": True,
    },
    {
        "name": "Disk not encrypted",
        "description": (
            "The system disk is not encrypted, so data could be read if the device is lost "
            "or stolen. Turn on BitLocker (Windows) or FileVault (macOS)."
        ),
        "metric": "not_encrypted",
        "threshold": 0,
        "priority": "p3",
        "category": "security",
        "auto_resolve": True,
    },
    {
        "name": "No updates for 30 days",
        "description": (
            "No operating-system updates were installed for a month. Check Windows Update "
            "(or Software Update / apt) for errors, and that the device is left on to update."
        ),
        "metric": "days_since_update",
        "threshold": 30,
        "priority": "p3",
        "category": "security",
        "auto_resolve": True,
    },
]


def add_rules(apps, schema_editor):
    AlertRule = apps.get_model("alerts", "AlertRule")
    for rule in SECURITY_RULES:
        AlertRule.objects.get_or_create(name=rule["name"], defaults=rule)


def remove_rules(apps, schema_editor):
    AlertRule = apps.get_model("alerts", "AlertRule")
    AlertRule.objects.filter(name__in=[r["name"] for r in SECURITY_RULES]).delete()


class Migration(migrations.Migration):
    dependencies = [("alerts", "0003_alertrule_security_metrics")]

    operations = [migrations.RunPython(add_rules, remove_rules)]
