"""/api/alert-rules/ - technicians can look, admins can change."""
import pytest
from django.urls import reverse

from alerts.engine import run_alert_rules

LIST = reverse("alertrule-list")

NEW_RULE = {
    "name": "CPU stuck high",
    "metric": "cpu_percent",
    "threshold": 95,
    "sustained_minutes": 15,
    "priority": "p3",
}


@pytest.mark.django_db
def test_technicians_can_see_rules(client_for, make_user, make_rule):
    make_rule(name="Disk check")
    rows = client_for(make_user("technician")).get(LIST).json()
    row = next(r for r in rows if r["name"] == "Disk check")
    assert row["condition_text"] == "Disk usage >= 90%"


@pytest.mark.django_db
def test_end_users_cannot_see_rules(client_for, make_user):
    assert client_for(make_user("end_user")).get(LIST).status_code == 403


@pytest.mark.django_db
def test_only_admins_can_create_rules(client_for, make_user):
    tech = client_for(make_user("technician"))
    assert tech.post(LIST, NEW_RULE, format="json").status_code == 403


@pytest.mark.django_db
def test_admin_creates_rule(client_for, make_user):
    response = client_for(make_user("admin")).post(LIST, NEW_RULE, format="json")
    assert response.status_code == 201
    assert response.json()["condition_text"] == "CPU usage >= 95% for 15 minutes"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("changes", "bad_field"),
    [
        ({"threshold": 150}, "threshold"),  # not a real percentage
        ({"threshold": 0}, "threshold"),
        ({"metric": "offline_hours", "threshold": 24, "sustained_minutes": 5},
         "sustained_minutes"),
        ({"metric": "offline_hours", "threshold": 9999, "sustained_minutes": 0}, "threshold"),
        ({"sustained_minutes": 5000}, "sustained_minutes"),
    ],
)
def test_nonsense_rules_are_rejected(client_for, make_user, changes, bad_field):
    response = client_for(make_user("admin")).post(LIST, {**NEW_RULE, **changes}, format="json")
    assert response.status_code == 400
    assert bad_field in response.json()


@pytest.mark.django_db
def test_incident_history(client_for, make_user, make_rule, device, report, now):
    rule = make_rule()
    report(device, disk=96)
    run_alert_rules(now)

    url = reverse("alertrule-incidents", args=[rule.pk])
    incidents = client_for(make_user("technician")).get(url).json()

    assert incidents[0]["device_hostname"] == "LAB2-PC-14"
    assert incidents[0]["ticket_reference"].startswith("FD-")
    assert incidents[0]["cleared_at"] is None
