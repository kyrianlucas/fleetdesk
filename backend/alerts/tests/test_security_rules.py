"""Alert rules for security problems: antivirus off, not encrypted, updates overdue."""
import pytest
from django.urls import reverse

from alerts.engine import check_condition, run_alert_rules
from alerts.models import AlertRule
from devices.models import Device
from tickets.models import Ticket

M = AlertRule.Metric


def set_security(device, **fields):
    Device.objects.filter(pk=device.pk).update(**fields)
    device.refresh_from_db()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("metric", "threshold", "fields", "expected"),
    [
        (M.ANTIVIRUS_OFF, 0, {"antivirus_enabled": False}, True),
        (M.ANTIVIRUS_OFF, 0, {"antivirus_enabled": True}, False),
        (M.ANTIVIRUS_OFF, 0, {"antivirus_enabled": None}, None),  # unknown: can't tell
        (M.NOT_ENCRYPTED, 0, {"disk_encrypted": False}, True),
        (M.NOT_ENCRYPTED, 0, {"disk_encrypted": None}, None),
        (M.UPDATES_OVERDUE, 30, {"days_since_update": 45}, True),
        (M.UPDATES_OVERDUE, 30, {"days_since_update": 12}, False),
        (M.UPDATES_OVERDUE, 30, {"days_since_update": None}, None),
    ],
)
def test_security_conditions(make_rule, device, report, now, metric, threshold, fields,
                             expected):
    report(device)  # recent check-in: the device is online
    set_security(device, **fields)
    rule = make_rule(metric=metric, threshold=threshold)

    assert check_condition(rule, device, now)[0] is expected


@pytest.mark.django_db
def test_offline_device_is_cant_tell(make_rule, device, report, now):
    report(device, minutes_ago=30)
    set_security(device, antivirus_enabled=False)
    assert check_condition(make_rule(metric=M.ANTIVIRUS_OFF, threshold=0), device, now)[0] is None


@pytest.mark.django_db
def test_antivirus_off_opens_a_security_ticket_and_resolves_when_back_on(
    make_rule, device, report, now
):
    report(device)
    set_security(device, antivirus_enabled=False)
    make_rule(name="AV off (test)", metric=M.ANTIVIRUS_OFF, threshold=0, priority="p1",
              category="security")

    run_alert_rules(now)
    ticket = Ticket.objects.get(device=device)
    assert ticket.priority == "p1"
    assert ticket.category == "security"
    assert "Detected: Antivirus is off" in ticket.description

    set_security(device, antivirus_enabled=True)
    run_alert_rules(now)
    ticket.refresh_from_db()
    assert ticket.status == "resolved"


def test_condition_text_for_security_rules():
    assert AlertRule(metric=M.ANTIVIRUS_OFF, threshold=0).condition_text == "Antivirus turned off"
    assert AlertRule(metric=M.UPDATES_OVERDUE, threshold=30).condition_text == \
        "No updates installed for 30+ days"


@pytest.mark.django_db
def test_built_in_security_rules_are_installed():
    rules = {r.name: r for r in AlertRule.objects.all()}
    assert rules["Antivirus turned off"].priority == "p1"
    assert rules["Antivirus turned off"].category == "security"
    assert rules["Disk not encrypted"].metric == M.NOT_ENCRYPTED
    assert rules["No updates for 30 days"].threshold == 30


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("body", "status", "bad_field"),
    [
        ({"metric": "antivirus_off"}, 201, None),  # yes/no rule: no threshold needed
        ({"metric": "antivirus_off", "sustained_minutes": 5}, 400, "sustained_minutes"),
        ({"metric": "days_since_update", "threshold": 0}, 400, "threshold"),
        ({"metric": "days_since_update", "threshold": 400}, 400, "threshold"),
        ({"metric": "days_since_update"}, 400, "threshold"),
        ({"metric": "disk_percent"}, 400, "threshold"),  # percent rules still need one
    ],
)
def test_security_rule_validation(client_for, make_user, body, status, bad_field):
    response = client_for(make_user("admin")).post(
        reverse("alertrule-list"), {"name": f"rule {body}", **body}, format="json"
    )
    assert response.status_code == status
    if bad_field:
        assert bad_field in response.json()
