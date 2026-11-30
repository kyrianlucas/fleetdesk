from datetime import timedelta

import pytest
from django.utils import timezone

from alerts.models import AlertRule
from devices.models import Device, HealthSnapshot


@pytest.fixture(autouse=True)
def _switch_off_default_rules(db):
    # The two built-in rules would also fire in these tests; each test creates
    # exactly the rules it's about instead.
    AlertRule.objects.update(enabled=False)


@pytest.fixture
def now():
    return timezone.now()


@pytest.fixture
def make_rule(db):
    def _make(**kwargs):
        kwargs.setdefault("name", f"Rule {AlertRule.objects.count() + 1}")
        kwargs.setdefault("metric", AlertRule.Metric.DISK)
        kwargs.setdefault("threshold", 90)
        kwargs.setdefault("priority", "p2")
        return AlertRule.objects.create(**kwargs)

    return _make


@pytest.fixture
def device(db):
    device, _ = Device.create_with_key(hostname="LAB2-PC-14", platform="windows")
    return device


@pytest.fixture
def report(now):
    """report(device, minutes_ago=0, disk=95, cpu=10, ram=40): pretend a check-in arrived."""

    def _report(device, minutes_ago=0, disk=50.0, cpu=10.0, ram=40.0):
        received = now - timedelta(minutes=minutes_ago)
        snapshot = HealthSnapshot.objects.create(
            device=device, cpu_percent=cpu, ram_percent=ram, disk_percent=disk,
            ram_total_bytes=8 * 1024**3, disk_total_bytes=256 * 1024**3, uptime_seconds=3600,
        )
        # received_at is normally "now"; move it to the pretend time.
        HealthSnapshot.objects.filter(pk=snapshot.pk).update(received_at=received)
        Device.objects.filter(pk=device.pk).update(
            last_seen_at=received, latest_snapshot=snapshot
        )
        device.refresh_from_db()
        return snapshot

    return _report
