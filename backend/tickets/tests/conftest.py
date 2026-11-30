from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from devices.models import Device, HealthSnapshot
from tickets import services


class Clock:
    """A fake clock that tests can move forward: clock.advance(hours=2)."""

    def __init__(self, start):
        self.now = start

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


@pytest.fixture
def clock():
    fake = Clock(datetime(2026, 12, 1, 9, 0, tzinfo=UTC))
    with patch("django.utils.timezone.now", side_effect=lambda: fake.now):
        yield fake


@pytest.fixture
def teacher(make_user):
    return make_user("end_user", username="ms.jones")


@pytest.fixture
def other_teacher(make_user):
    return make_user("end_user", username="mr.smith")


@pytest.fixture
def tech(make_user):
    return make_user("technician", username="tech.sam")


@pytest.fixture
def make_ticket(db):
    def _make(requester=None, **kwargs):
        kwargs.setdefault("title", "Projector not working")
        return services.create_ticket(requester=requester, **kwargs)

    return _make


@pytest.fixture
def device_with_health(db):
    """A device whose latest check-in showed a 94% full disk."""
    device, _ = Device.create_with_key(hostname="ROOM12-PC", platform="windows")
    snapshot = HealthSnapshot.objects.create(
        device=device,
        cpu_percent=35,
        ram_percent=70,
        ram_total_bytes=8 * 1024**3,
        disk_percent=94,
        disk_total_bytes=256 * 1024**3,
        uptime_seconds=86400,
        logged_in_user="ms.jones",
    )
    device.record_checkin(snapshot)
    return device
