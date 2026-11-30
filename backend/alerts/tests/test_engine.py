"""Opening tickets, never duplicating them, and resolving them automatically."""
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError

from alerts.engine import run_alert_rules
from alerts.models import AlertIncident, AlertRule
from tickets import services
from tickets.models import Ticket


def tickets_for(device):
    return Ticket.objects.filter(device=device).order_by("id")


@pytest.mark.django_db
def test_matching_rule_opens_an_automatic_ticket(make_rule, device, report, now):
    report(device, disk=96)
    make_rule(name="Disk nearly full", priority="p2")

    result = run_alert_rules(now)

    assert len(result.opened) == 1
    ticket = tickets_for(device).get()
    assert ticket.title == "Disk nearly full: LAB2-PC-14"
    assert ticket.source == Ticket.Source.AUTOMATIC
    assert ticket.priority == "p2"
    assert ticket.requester is None
    assert "Detected: Disk usage is 96%" in ticket.description
    assert ticket.device_snapshot["metrics"]["disk_percent"] == 96  # frozen health


@pytest.mark.django_db
def test_no_duplicate_tickets_while_the_problem_lasts(make_rule, device, report, now):
    report(device, disk=96)
    make_rule()

    for _ in range(5):  # the scheduler runs every minute...
        run_alert_rules(now)

    assert tickets_for(device).count() == 1  # ...but there's still only ONE ticket


@pytest.mark.django_db
def test_resolving_the_ticket_without_fixing_it_does_not_spam(
    make_rule, device, report, now, make_user
):
    report(device, disk=96)
    make_rule()
    run_alert_rules(now)
    tech = make_user("technician")
    services.update_ticket(tickets_for(device).get(), actor=tech, status="resolved")

    run_alert_rules(now)  # disk is STILL 96%

    assert tickets_for(device).count() == 1  # same incident, no new ticket


@pytest.mark.django_db
def test_fixed_problem_clears_incident_and_resolves_ticket(make_rule, device, report, now):
    report(device, disk=96)
    make_rule(auto_resolve=True)
    run_alert_rules(now)

    report(device, disk=60)  # someone emptied the recycle bin
    result = run_alert_rules(now)

    assert len(result.cleared) == 1
    incident = AlertIncident.objects.get()
    assert incident.cleared_at is not None
    ticket = tickets_for(device).get()
    assert ticket.status == Ticket.Status.RESOLVED
    assert ticket.comments.get().body == "Problem cleared automatically: Disk usage is 60%."


@pytest.mark.django_db
def test_problem_coming_back_opens_a_new_ticket(make_rule, device, report, now):
    make_rule()
    report(device, disk=96)
    run_alert_rules(now)
    report(device, disk=60)
    run_alert_rules(now)
    report(device, disk=97)  # full again next week

    run_alert_rules(now)

    assert tickets_for(device).count() == 2
    assert AlertIncident.objects.filter(cleared_at__isnull=True).count() == 1


@pytest.mark.django_db
def test_without_auto_resolve_the_ticket_waits_for_a_human(make_rule, device, report, now):
    make_rule(auto_resolve=False)
    report(device, disk=96)
    run_alert_rules(now)
    report(device, disk=60)

    run_alert_rules(now)

    assert AlertIncident.objects.get().cleared_at is not None
    assert tickets_for(device).get().status == Ticket.Status.NEW


@pytest.mark.django_db
def test_device_going_offline_does_not_count_as_fixed(make_rule, device, report, now):
    make_rule()
    report(device, disk=96)
    run_alert_rules(now)

    report(device, minutes_ago=30, disk=96)  # last heard from 30 minutes ago
    run_alert_rules(now)

    assert AlertIncident.objects.get().cleared_at is None
    assert tickets_for(device).get().is_open


@pytest.mark.django_db
def test_disabled_rules_and_revoked_devices_are_ignored(make_rule, device, report, now):
    report(device, disk=99)
    make_rule(enabled=False)
    assert run_alert_rules(now).opened == []

    make_rule(name="enabled one")
    device.is_active = False
    device.save()
    assert run_alert_rules(now).opened == []


@pytest.mark.django_db
def test_database_refuses_two_active_incidents_for_same_rule_and_device(make_rule, device, now):
    rule = make_rule()
    AlertIncident.objects.create(rule=rule, device=device, opened_at=now)
    with pytest.raises(IntegrityError):
        AlertIncident.objects.create(rule=rule, device=device, opened_at=now)


@pytest.mark.django_db
def test_default_rules_are_installed():
    names = set(AlertRule.objects.values_list("name", flat=True))
    assert {"Disk almost full", "Device offline for 24 hours"} <= names


@pytest.mark.django_db
def test_scheduler_runs_the_rules(make_rule, device, report):
    report(device, disk=96)
    make_rule(name="Disk almost full (test)")
    out = StringIO()

    call_command("run_scheduler", "--once", stdout=out)

    assert "Opened FD-" in out.getvalue()
    assert "LAB2-PC-14" in out.getvalue()
