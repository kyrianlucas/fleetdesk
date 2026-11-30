"""The scheduler job that notices devices which stopped checking in."""
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.utils import timezone

from devices.models import Device
from devices.tasks import check_offline_devices


def device_last_seen(seconds_ago, hostname="LIB-PC-01", **fields):
    device, _ = Device.create_with_key(hostname=hostname, platform="windows", **fields)
    device.last_seen_at = timezone.now() - timedelta(seconds=seconds_ago)
    device.status = Device.Status.GREEN
    device.save()
    return device


@pytest.mark.django_db
def test_silent_device_turns_red_and_is_broadcast():
    device = device_last_seen(seconds_ago=300)

    with patch("devices.tasks.broadcast_device") as broadcast:
        changed = check_offline_devices()

    device.refresh_from_db()
    assert device.status == Device.Status.RED
    assert device.status_reasons[0]["code"] == "offline"
    assert changed == [device]
    broadcast.assert_called_once_with(device)


@pytest.mark.django_db
def test_recently_seen_device_is_left_alone():
    device = device_last_seen(seconds_ago=30)

    with patch("devices.tasks.broadcast_device") as broadcast:
        assert check_offline_devices() == []

    device.refresh_from_db()
    assert device.status == Device.Status.GREEN
    broadcast.assert_not_called()


@pytest.mark.django_db
def test_already_offline_device_is_not_announced_again_every_minute():
    device_last_seen(seconds_ago=300)
    with patch("devices.tasks.broadcast_device"):
        check_offline_devices()

    with patch("devices.tasks.broadcast_device") as broadcast:
        assert check_offline_devices() == []
    broadcast.assert_not_called()


@pytest.mark.django_db
def test_revoked_devices_are_ignored():
    device = device_last_seen(seconds_ago=300, is_active=False)
    with patch("devices.tasks.broadcast_device"):
        assert check_offline_devices() == []
    device.refresh_from_db()
    assert device.status == Device.Status.GREEN


@pytest.mark.django_db
def test_offline_limit_comes_from_settings(settings):
    settings.HEALTH_THRESHOLDS = {**settings.HEALTH_THRESHOLDS, "offline_after_seconds": 600}
    device_last_seen(seconds_ago=300)
    with patch("devices.tasks.broadcast_device"):
        assert check_offline_devices() == []  # 5 min is fine when the limit is 10 min


@pytest.mark.django_db
def test_run_scheduler_once_command():
    device_last_seen(seconds_ago=300, hostname="GYM-PC-03")
    out = StringIO()

    with patch("devices.tasks.broadcast_device"):
        call_command("run_scheduler", "--once", stdout=out)

    assert "GYM-PC-03" in out.getvalue()


@pytest.mark.django_db
def test_scheduler_survives_a_failing_round():
    with patch(
        "devices.management.commands.run_scheduler.check_offline_devices",
        side_effect=RuntimeError("database restarting"),
    ):
        call_command("run_scheduler", "--once", stdout=StringIO())  # must not raise
