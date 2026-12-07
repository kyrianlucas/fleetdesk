"""Staff endpoints: /api/enrollment-tokens/ and /api/devices/."""
import pytest
from django.urls import reverse

from devices.keys import hash_key
from devices.models import EnrollmentToken

TOKENS_URL = reverse("enrollmenttoken-list")
DEVICES_URL = reverse("device-list")


# --- Enrollment tokens (admins only) -----------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize("role", ["end_user", "technician"])
def test_only_admins_can_create_enrollment_tokens(client_for, make_user, role):
    client = client_for(make_user(role))
    assert client.post(TOKENS_URL, {"name": "x"}, format="json").status_code == 403


@pytest.mark.django_db
def test_admin_creates_token_and_sees_secret_only_once(client_for, make_user):
    client = client_for(make_user("admin"))

    created = client.post(
        TOKENS_URL, {"name": "Lab 3", "expires_in_days": 3, "max_uses": 30}, format="json"
    )
    assert created.status_code == 201
    raw = created.json()["token"]
    assert raw.startswith("fde_")
    assert created.json()["max_uses"] == 30

    token = EnrollmentToken.objects.get()
    assert token.token_hash == hash_key(raw)

    # Listing later only shows the short prefix, never the full secret.
    listed = client.get(TOKENS_URL).json()[0]
    assert "token" not in listed
    assert listed["token_prefix"] == raw[:12]


@pytest.mark.django_db
def test_token_lifetime_is_capped_at_90_days(client_for, make_user):
    client = client_for(make_user("admin"))
    response = client.post(TOKENS_URL, {"name": "forever", "expires_in_days": 365}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_deleting_a_token_revokes_it(client_for, make_user, enrollment):
    token, _ = enrollment
    client = client_for(make_user("admin"))

    response = client.delete(reverse("enrollmenttoken-detail", args=[token.pk]))

    assert response.status_code == 204
    token.refresh_from_db()
    assert token.revoked and not token.is_usable


# --- Devices -----------------------------------------------------------

@pytest.mark.django_db
def test_end_users_cannot_see_devices(client_for, make_user, device_and_key):
    client = client_for(make_user("end_user"))
    assert client.get(DEVICES_URL).status_code == 403


@pytest.mark.django_db
def test_technician_sees_devices_with_latest_health_but_no_secrets(
    client_for, make_user, agent_client, device_and_key, snapshot_payload
):
    device, key = device_and_key
    agent_client(key).post(reverse("agent_checkin"), snapshot_payload, format="json")

    response = client_for(make_user("technician")).get(DEVICES_URL)

    assert response.status_code == 200
    row = response.json()["results"][0]
    assert row["hostname"] == "LIB-PC-01"
    assert row["latest_snapshot"]["disk_percent"] == 72.4
    assert "key_hash" not in row
    assert key not in str(response.content)


@pytest.mark.django_db
def test_snapshot_history_newest_first(
    client_for, make_user, agent_client, device_and_key, snapshot_payload
):
    device, key = device_and_key
    for cpu in (10, 20, 30):
        agent_client(key).post(
            reverse("agent_checkin"), {**snapshot_payload, "cpu_percent": cpu}, format="json"
        )

    url = reverse("device-snapshots", args=[device.pk])
    history = client_for(make_user("technician")).get(url).json()

    assert [s["cpu_percent"] for s in history] == [30, 20, 10]


@pytest.mark.django_db
def test_snapshot_history_by_hours_is_thinned_out(client_for, make_user, device_and_key):
    from datetime import timedelta

    from django.utils import timezone

    from devices.models import HealthSnapshot

    device, _ = device_and_key
    now = timezone.now()
    for minutes_ago in range(0, 24 * 60, 2):  # 720 reports over the last 24 hours
        snap = HealthSnapshot.objects.create(
            device=device, cpu_percent=10, ram_percent=20, disk_percent=30,
            ram_total_bytes=1, disk_total_bytes=1, uptime_seconds=1,
        )
        HealthSnapshot.objects.filter(pk=snap.pk).update(
            received_at=now - timedelta(minutes=minutes_ago)
        )
    old = HealthSnapshot.objects.create(
        device=device, cpu_percent=99, ram_percent=99, disk_percent=99,
        ram_total_bytes=1, disk_total_bytes=1, uptime_seconds=1,
    )
    HealthSnapshot.objects.filter(pk=old.pk).update(received_at=now - timedelta(hours=30))
    client = client_for(make_user("technician"))
    url = reverse("device-snapshots", args=[device.pk])

    day = client.get(url, {"hours": 24}).json()
    assert 100 <= len(day) <= 150  # thinned out from 720
    assert all(s["cpu_percent"] == 10 for s in day)  # the 30-hour-old report is excluded

    assert client.get(url, {"hours": 0}).status_code == 400
    assert client.get(url, {"hours": "lots"}).status_code == 400


@pytest.mark.django_db
def test_technician_cannot_revoke_device(client_for, make_user, device_and_key):
    device, _ = device_and_key
    client = client_for(make_user("technician"))
    assert client.post(reverse("device-revoke", args=[device.pk])).status_code == 403


@pytest.mark.django_db
def test_admin_revokes_stolen_laptop_and_it_can_no_longer_check_in(
    client_for, make_user, agent_client, device_and_key, snapshot_payload
):
    device, key = device_and_key
    client = client_for(make_user("admin"))

    assert client.post(reverse("device-revoke", args=[device.pk])).status_code == 200

    response = agent_client(key).post(reverse("agent_checkin"), snapshot_payload, format="json")
    assert response.status_code == 401
