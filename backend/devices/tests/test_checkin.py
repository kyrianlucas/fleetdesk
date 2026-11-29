"""POST /api/agent/checkin/ - agents sending health reports."""
import pytest
from django.urls import reverse
from rest_framework.throttling import SimpleRateThrottle

from devices.authentication import DeviceRateThrottle
from devices.models import Device

URL = reverse("agent_checkin")


@pytest.mark.django_db
def test_checkin_stores_snapshot_and_updates_device(
    agent_client, device_and_key, snapshot_payload
):
    device, key = device_and_key
    response = agent_client(key).post(URL, snapshot_payload, format="json")

    assert response.status_code == 201
    device.refresh_from_db()
    assert device.last_seen_at is not None
    assert device.latest_snapshot.cpu_percent == 23.5
    assert device.latest_snapshot.logged_in_user == "jdoe"
    assert device.os_version == "Windows 11 Pro 23H2"
    assert device.snapshots.count() == 1


@pytest.mark.django_db
def test_checkin_without_key_is_rejected(api_client, snapshot_payload):
    response = api_client.post(URL, snapshot_payload, format="json")
    assert response.status_code == 401


@pytest.mark.django_db
def test_checkin_with_wrong_key_is_rejected(agent_client, device_and_key, snapshot_payload):
    response = agent_client("fdd_made-up-key").post(URL, snapshot_payload, format="json")
    assert response.status_code == 401


@pytest.mark.django_db
def test_revoked_device_cannot_check_in(agent_client, device_and_key, snapshot_payload):
    device, key = device_and_key
    device.is_active = False
    device.save()

    response = agent_client(key).post(URL, snapshot_payload, format="json")
    assert response.status_code == 401


@pytest.mark.django_db
def test_logged_in_staff_cannot_pretend_to_be_a_device(
    client_for, make_user, snapshot_payload
):
    """A user's JWT login must not work on agent endpoints."""
    client = client_for(make_user("admin"))
    response = client.post(URL, snapshot_payload, format="json")
    assert response.status_code in (401, 403)


@pytest.mark.django_db
def test_device_key_does_not_work_on_staff_endpoints(agent_client, device_and_key):
    """...and the other way round: a device key can't read the device list."""
    _, key = device_and_key
    response = agent_client(key).get(reverse("device-list"))
    assert response.status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize("field,bad_value", [("cpu_percent", 150), ("disk_percent", -5)])
def test_impossible_values_are_rejected(
    agent_client, device_and_key, snapshot_payload, field, bad_value
):
    _, key = device_and_key
    snapshot_payload[field] = bad_value
    response = agent_client(key).post(URL, snapshot_payload, format="json")

    assert response.status_code == 400
    assert field in response.json()


@pytest.mark.django_db
def test_missing_fields_are_rejected(agent_client, device_and_key):
    _, key = device_and_key
    response = agent_client(key).post(URL, {"cpu_percent": 10}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_checkins_are_rate_limited_per_device(
    agent_client, snapshot_payload, monkeypatch
):
    monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", {"agent_checkin": "2/minute"})
    _, key_a = Device.create_with_key(hostname="A", platform="linux")
    _, key_b = Device.create_with_key(hostname="B", platform="linux")

    codes_a = [agent_client(key_a).post(URL, snapshot_payload, format="json").status_code
               for _ in range(3)]
    code_b = agent_client(key_b).post(URL, snapshot_payload, format="json").status_code

    assert codes_a == [201, 201, 429]
    assert code_b == 201  # device B has its own limit, unaffected by A
    assert DeviceRateThrottle.scope == "agent_checkin"
