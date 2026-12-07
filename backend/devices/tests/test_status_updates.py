"""Status is saved on check-in, and every check-in is broadcast to dashboards."""
from unittest.mock import patch

import pytest
from django.urls import reverse

from devices.models import Device
from devices.realtime import broadcast_device

CHECKIN = reverse("agent_checkin")


@pytest.mark.django_db
def test_new_device_starts_red_until_it_checks_in(device_and_key):
    device, _ = device_and_key
    assert device.status == Device.Status.RED


@pytest.mark.django_db
def test_healthy_checkin_turns_device_green(agent_client, device_and_key, snapshot_payload):
    device, key = device_and_key
    agent_client(key).post(CHECKIN, snapshot_payload, format="json")

    device.refresh_from_db()
    assert device.status == Device.Status.GREEN
    assert device.status_reasons == []
    assert device.status_changed_at is not None


@pytest.mark.django_db
def test_status_changed_at_only_moves_when_the_colour_changes(
    agent_client, device_and_key, snapshot_payload
):
    device, key = device_and_key
    client = agent_client(key)

    client.post(CHECKIN, {**snapshot_payload, "disk_percent": 95}, format="json")
    device.refresh_from_db()
    assert device.status == Device.Status.RED
    turned_red_at = device.status_changed_at

    client.post(CHECKIN, {**snapshot_payload, "disk_percent": 96}, format="json")
    device.refresh_from_db()
    assert device.status_changed_at == turned_red_at  # still red: same moment
    assert device.status_reasons[0]["message"].startswith("Disk 96%")  # details refresh


@pytest.mark.django_db
def test_api_shows_status_and_reasons(
    client_for, make_user, agent_client, device_and_key, snapshot_payload
):
    _, key = device_and_key
    agent_client(key).post(CHECKIN, {**snapshot_payload, "cpu_percent": 97}, format="json")

    row = client_for(make_user("technician")).get(reverse("device-list")).json()["results"][0]

    assert row["status"] == "yellow"
    assert row["status_reasons"][0]["code"] == "cpu_high"


@pytest.mark.django_db
def test_checkin_is_broadcast_after_it_is_saved(
    agent_client, device_and_key, snapshot_payload, django_capture_on_commit_callbacks
):
    device, key = device_and_key
    with (
        patch("devices.views.broadcast_device") as broadcast,
        django_capture_on_commit_callbacks(execute=True),
    ):
        agent_client(key).post(CHECKIN, snapshot_payload, format="json")

    broadcast.assert_called_once()
    assert broadcast.call_args.args[0].pk == device.pk


@pytest.mark.django_db
def test_redis_down_does_not_break_checkins(
    agent_client, device_and_key, snapshot_payload, django_capture_on_commit_callbacks
):
    """Live updates are nice to have; storing the health data is essential."""
    _, key = device_and_key
    with (
        patch("devices.realtime.get_channel_layer", side_effect=ConnectionError("redis down")),
        django_capture_on_commit_callbacks(execute=True),
    ):
        response = agent_client(key).post(CHECKIN, snapshot_payload, format="json")

    assert response.status_code == 201


@pytest.mark.django_db
def test_broadcast_device_never_raises(device_and_key):
    device, _ = device_and_key
    with patch("devices.realtime.get_channel_layer", side_effect=RuntimeError("boom")):
        broadcast_device(device)  # no exception = pass


@pytest.mark.django_db
def test_status_filter_and_summary(client_for, make_user):
    for name, status in [("A", "green"), ("B", "green"), ("C", "yellow"), ("D", "red")]:
        device, _ = Device.create_with_key(hostname=name, platform="linux")
        Device.objects.filter(pk=device.pk).update(status=status)
    revoked, _ = Device.create_with_key(hostname="OLD", platform="linux", is_active=False)

    client = client_for(make_user("technician"))

    reds = client.get(reverse("device-list"), {"status": "red"}).json()["results"]
    assert [d["hostname"] for d in reds] == ["D"]

    summary = client.get(reverse("device-summary")).json()
    assert summary == {"green": 2, "yellow": 1, "red": 1, "total": 4}  # revoked not counted
