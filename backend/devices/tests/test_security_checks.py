"""Security checks: received with check-ins, stored on the device, turned into reasons."""
from datetime import UTC, datetime

import pytest
from django.urls import reverse

from devices.health import RED, YELLOW, Thresholds, evaluate, security_reasons

CHECKIN = reverse("agent_checkin")
ALL_GOOD = {
    "antivirus_enabled": True, "antivirus_up_to_date": True, "firewall_enabled": True,
    "disk_encrypted": True, "reboot_pending": False, "days_since_update": 5,
}


def codes(reasons):
    return [r["code"] for r in reasons]


# --- The rules (no database) -----------------------------------------------------

def test_all_good_means_no_reasons():
    assert security_reasons(ALL_GOOD, Thresholds()) == []


@pytest.mark.parametrize(
    ("problem", "code", "level"),
    [
        ({"antivirus_enabled": False}, "antivirus_off", RED),
        ({"antivirus_up_to_date": False}, "antivirus_outdated", YELLOW),
        ({"firewall_enabled": False}, "firewall_off", YELLOW),
        ({"disk_encrypted": False}, "not_encrypted", YELLOW),
        ({"reboot_pending": True}, "reboot_pending", YELLOW),
        ({"days_since_update": 31}, "updates_overdue", YELLOW),
    ],
)
def test_each_problem_has_a_reason(problem, code, level):
    reasons = security_reasons({**ALL_GOOD, **problem}, Thresholds())
    assert codes(reasons) == [code]
    assert reasons[0]["level"] == level


def test_unknown_is_never_a_problem():
    """None = "couldn't check" (e.g. no admin rights, or not possible on this OS)."""
    assert security_reasons({field: None for field in ALL_GOOD}, Thresholds()) == []


def test_antivirus_off_hides_the_outdated_definitions_warning():
    reasons = security_reasons({**ALL_GOOD, "antivirus_enabled": False,
                                "antivirus_up_to_date": False}, Thresholds())
    assert codes(reasons) == ["antivirus_off"]


def test_update_threshold_is_configurable():
    strict = Thresholds(update_max_days=7)
    assert codes(security_reasons({"days_since_update": 8}, strict)) == ["updates_overdue"]
    assert security_reasons({"days_since_update": 30}, Thresholds()) == []  # exactly 30: fine


def test_antivirus_off_makes_a_healthy_device_red():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    status, reasons = evaluate(last_seen_at=now, snapshot=None, now=now,
                               security={**ALL_GOOD, "antivirus_enabled": False},
                               thresholds=Thresholds())
    assert status == RED


# --- Through the API ---------------------------------------------------------------

@pytest.mark.django_db
def test_checkin_with_security_is_stored_on_the_device(
    agent_client, device_and_key, snapshot_payload
):
    device, key = device_and_key
    report = {**snapshot_payload, "security": {**ALL_GOOD, "disk_encrypted": False,
                                                "checked_at": "2026-12-01T10:00:00+00:00"}}

    response = agent_client(key).post(CHECKIN, report, format="json")

    assert response.status_code == 201
    device.refresh_from_db()
    assert device.disk_encrypted is False
    assert device.antivirus_enabled is True
    assert device.security_checked_at is not None
    assert device.status == "yellow"
    assert "not_encrypted" in codes(device.status_reasons)


@pytest.mark.django_db
def test_checkin_without_security_keeps_the_last_answers(
    agent_client, device_and_key, snapshot_payload
):
    """The agent only re-checks hourly, and old agents never send security."""
    device, key = device_and_key
    client = agent_client(key)
    client.post(CHECKIN, {**snapshot_payload, "security": {**ALL_GOOD, "reboot_pending": True}},
                format="json")

    client.post(CHECKIN, snapshot_payload, format="json")

    device.refresh_from_db()
    assert device.reboot_pending is True
    assert "reboot_pending" in codes(device.status_reasons)


@pytest.mark.django_db
def test_missing_answers_become_unknown(agent_client, device_and_key, snapshot_payload):
    device, key = device_and_key
    agent_client(key).post(CHECKIN, {**snapshot_payload, "security": {"firewall_enabled": True}},
                           format="json")
    device.refresh_from_db()
    assert device.firewall_enabled is True
    assert device.disk_encrypted is None


@pytest.mark.django_db
@pytest.mark.parametrize("bad", [{"days_since_update": -1}, {"antivirus_enabled": "maybe"}])
def test_nonsense_security_values_are_rejected(agent_client, device_and_key, snapshot_payload,
                                               bad):
    _, key = device_and_key
    response = agent_client(key).post(CHECKIN, {**snapshot_payload, "security": bad},
                                      format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_device_api_shows_security_with_the_threshold(
    client_for, make_user, agent_client, device_and_key, snapshot_payload
):
    device, key = device_and_key
    detail = reverse("device-detail", args=[device.pk])
    tech = client_for(make_user("technician"))
    assert tech.get(detail).json()["security"] is None  # never checked yet

    agent_client(key).post(CHECKIN, {**snapshot_payload, "security": ALL_GOOD}, format="json")

    security = tech.get(detail).json()["security"]
    assert security["disk_encrypted"] is True
    assert security["update_max_days"] == 30
    assert security["checked_at"]
