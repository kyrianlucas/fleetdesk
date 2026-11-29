"""POST /api/agent/enroll/ - trading an enrollment token for a device key."""
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from devices.keys import hash_key
from devices.models import Device, EnrollmentToken

URL = reverse("agent_enroll")


def enroll(api_client, raw_token, **overrides):
    body = {
        "enrollment_token": raw_token,
        "hostname": "LIB-PC-07",
        "platform": "windows",
        "os_version": "Windows 11 Pro",
        "agent_version": "0.1.0",
        **overrides,
    }
    return api_client.post(URL, body, format="json")


@pytest.mark.django_db
def test_valid_token_creates_device_and_returns_key_once(api_client, enrollment):
    token, raw = enrollment
    response = enroll(api_client, raw)

    assert response.status_code == 201
    body = response.json()
    assert body["device_key"].startswith("fdd_")
    assert body["checkin_interval_seconds"] == 30

    device = Device.objects.get(pk=body["device_id"])
    assert device.hostname == "LIB-PC-07"
    assert device.enrolled_via == token
    # The database holds the hash, never the key itself.
    assert device.key_hash == hash_key(body["device_key"])
    assert body["device_key"] not in device.key_hash


@pytest.mark.django_db
def test_each_device_gets_its_own_key(api_client, enrollment):
    _, raw = enrollment
    first = enroll(api_client, raw, hostname="A").json()["device_key"]
    second = enroll(api_client, raw, hostname="B").json()["device_key"]
    assert first != second


@pytest.mark.django_db
def test_enrollment_increments_use_count(api_client, enrollment):
    token, raw = enrollment
    enroll(api_client, raw)
    token.refresh_from_db()
    assert token.use_count == 1


@pytest.mark.django_db
def test_wrong_token_is_rejected(api_client, enrollment):
    response = enroll(api_client, "fde_this-is-not-a-real-token")
    assert response.status_code == 403
    assert Device.objects.count() == 0


@pytest.mark.django_db
def test_expired_token_is_rejected(api_client, enrollment):
    token, raw = enrollment
    token.expires_at = timezone.now() - timedelta(seconds=1)
    token.save()

    assert enroll(api_client, raw).status_code == 403


@pytest.mark.django_db
def test_revoked_token_is_rejected(api_client, enrollment):
    token, raw = enrollment
    token.revoked = True
    token.save()

    assert enroll(api_client, raw).status_code == 403


@pytest.mark.django_db
def test_max_uses_is_enforced(api_client):
    _, raw = EnrollmentToken.create_token(name="One laptop only", max_uses=1)

    assert enroll(api_client, raw, hostname="first").status_code == 201
    assert enroll(api_client, raw, hostname="second").status_code == 403


@pytest.mark.django_db
def test_invalid_platform_is_rejected(api_client, enrollment):
    _, raw = enrollment
    response = enroll(api_client, raw, platform="amiga")
    assert response.status_code == 400
    assert "platform" in response.json()
