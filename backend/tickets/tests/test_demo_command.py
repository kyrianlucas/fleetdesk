from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from accounts.models import User
from devices.models import Device, HealthSnapshot
from tickets.models import Ticket


def run(*args):
    out = StringIO()
    call_command(*args, stdout=out)
    return out.getvalue()


def reported_device(hostname, platform):
    device, _ = Device.create_with_key(hostname=hostname, platform=platform)
    snapshot = HealthSnapshot.objects.create(
        device=device, cpu_percent=20, ram_percent=89, disk_percent=60,
        ram_total_bytes=1, disk_total_bytes=1, uptime_seconds=1,
    )
    device.record_checkin(snapshot)
    return device


@pytest.fixture
def demo_world(make_user):
    reported_device("TCH-LAPTOP-01", "windows")
    reported_device("ART-MAC-02", "macos")
    run("demo_assets")  # creates the demo teachers
    return make_user("technician", username="sam")


@pytest.mark.django_db
def test_creates_tickets_at_different_stages(demo_world):
    output = run("demo_tickets", "--technician", "sam")

    assert "Created 6" in output
    statuses = dict(Ticket.objects.values_list("title", "status"))
    assert statuses["Laptop very slow since Monday"] == "on_hold"
    assert statuses["Projector in the library shows no picture"] == "new"
    assert statuses["Printer jam in the staff room"] == "resolved"

    slow = Ticket.objects.get(title="Laptop very slow since Monday")
    assert slow.device.hostname == "TCH-LAPTOP-01"
    assert slow.device_snapshot["metrics"]["ram_percent"] == 89  # frozen device health
    # ...captured when the (backdated) ticket was reported, not when the command ran
    assert slow.device_snapshot["captured_at"] == slow.created_at.isoformat()
    assert slow.comments.filter(is_internal=True).exists()
    # comments and history are backdated too, so the story reads in order
    assert slow.events.get(field="created").created_at == slow.created_at
    assert all(c.created_at > slow.created_at for c in slow.comments.all())

    overdue = Ticket.objects.get(title="Whole Lab 1 keeps dropping off the Wi-Fi")
    assert overdue.sla_status()["state"] == "breached"  # a P1 reported 6 hours ago


@pytest.mark.django_db
def test_running_twice_does_not_duplicate(demo_world):
    run("demo_tickets", "--technician", "sam")
    assert "Created 0" in run("demo_tickets", "--technician", "sam")
    assert Ticket.objects.count() == 6


@pytest.mark.django_db
def test_refuses_to_run_before_the_devices_have_reported(make_user):
    """Found in a screenshot: tickets froze a useless 'has never checked in' snapshot."""
    Device.create_with_key(hostname="TCH-LAPTOP-01", platform="windows")  # never checked in
    run("demo_assets")
    make_user("technician", username="sam")

    with pytest.raises(CommandError, match="hasn't checked in yet"):
        run("demo_tickets", "--technician", "sam")


@pytest.mark.django_db
def test_needs_a_real_technician(demo_world):
    User.objects.create_user("teacher", role="end_user")
    with pytest.raises(CommandError):
        run("demo_tickets", "--technician", "teacher")
    with pytest.raises(CommandError):
        run("demo_tickets", "--technician", "nobody")
