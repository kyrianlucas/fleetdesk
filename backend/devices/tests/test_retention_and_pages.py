"""Deleting old health reports, and lists that come in pages."""
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from devices.management.commands.run_scheduler import Command as Scheduler
from devices.models import Device, HealthSnapshot
from devices.tasks import prune_old_snapshots
from tickets import services


def report(device, days_ago, cpu=10.0):
    snapshot = HealthSnapshot.objects.create(
        device=device, cpu_percent=cpu, ram_percent=40, disk_percent=50,
        ram_total_bytes=1, disk_total_bytes=1, uptime_seconds=1,
    )
    HealthSnapshot.objects.filter(pk=snapshot.pk).update(
        received_at=timezone.now() - timedelta(days=days_ago)
    )
    return snapshot


def make_device(hostname="LIB-PC-01", **fields):
    device, _ = Device.create_with_key(hostname=hostname, platform="windows", **fields)
    return device


# --- Data retention ----------------------------------------------------------------

@pytest.mark.django_db
def test_old_reports_are_deleted_recent_ones_kept():
    device = make_device()
    old = [report(device, days_ago=d) for d in (31, 45, 90)]
    recent = [report(device, days_ago=d) for d in (0, 5, 29)]
    Device.objects.filter(pk=device.pk).update(latest_snapshot=recent[0])

    deleted = prune_old_snapshots()

    assert deleted == 3
    remaining = set(HealthSnapshot.objects.values_list("pk", flat=True))
    assert remaining == {s.pk for s in recent}
    assert not remaining & {s.pk for s in old}


@pytest.mark.django_db
def test_a_devices_latest_report_is_kept_however_old():
    """A laptop switched off for months: its last report is all we know about it."""
    device = make_device()
    last = report(device, days_ago=200)
    report(device, days_ago=210)
    Device.objects.filter(pk=device.pk).update(latest_snapshot=last)

    prune_old_snapshots()

    assert list(HealthSnapshot.objects.values_list("pk", flat=True)) == [last.pk]
    device.refresh_from_db()
    assert device.latest_snapshot == last


@pytest.mark.django_db
def test_retention_period_comes_from_settings(settings):
    settings.SNAPSHOT_RETENTION_DAYS = 7
    device = make_device()
    report(device, days_ago=10)
    keep = report(device, days_ago=3)
    Device.objects.filter(pk=device.pk).update(latest_snapshot=keep)

    assert prune_old_snapshots() == 1


@pytest.mark.django_db
def test_deletes_in_batches():
    device = make_device()
    for _ in range(7):
        report(device, days_ago=60)

    assert prune_old_snapshots(batch_size=3) == 7  # 3 + 3 + 1
    assert HealthSnapshot.objects.count() == 0


@pytest.mark.django_db
def test_tickets_keep_their_frozen_health_after_clean_up():
    device = make_device()
    old = report(device, days_ago=60, cpu=77)
    device.record_checkin(old)
    ticket = services.create_ticket(title="Slow", device=device)
    newer = report(device, days_ago=0)
    Device.objects.filter(pk=device.pk).update(latest_snapshot=newer)

    prune_old_snapshots()

    ticket.refresh_from_db()
    assert ticket.device_snapshot["metrics"]["cpu_percent"] == 77  # its own copy


@pytest.mark.django_db
def test_scheduler_cleans_up_at_most_once_an_hour():
    scheduler = Scheduler(stdout=StringIO())
    now = [1000.0]
    scheduler.clock = lambda: now[0]

    with patch("devices.management.commands.run_scheduler.prune_old_snapshots",
               return_value=0) as prune:
        scheduler.run_jobs()  # first round: cleans up
        now[0] += 60
        scheduler.run_jobs()  # a minute later: skips
        now[0] += 3600
        scheduler.run_jobs()  # an hour later: cleans up again

    assert prune.call_count == 2


@pytest.mark.django_db
def test_scheduler_reports_what_it_deleted():
    device = make_device()
    report(device, days_ago=60)
    out = StringIO()
    call_command("run_scheduler", "--once", stdout=out)
    assert "Deleted 1 old health report(s)" in out.getvalue()


# --- Pages ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_device_list_comes_in_pages(client_for, make_user):
    for n in range(60):
        make_device(f"PC-{n:02d}")
    client = client_for(make_user("technician"))

    first = client.get(reverse("device-list")).json()
    assert first["count"] == 60
    assert len(first["results"]) == 50  # default page size
    assert first["next"] is not None
    assert first["previous"] is None

    second = client.get(reverse("device-list"), {"page": 2}).json()
    assert [d["hostname"] for d in second["results"]] == [f"PC-{n}" for n in range(50, 60)]


@pytest.mark.django_db
def test_page_size_can_be_chosen_but_is_capped(client_for, make_user):
    for n in range(5):
        make_device(f"PC-{n}")
    client = client_for(make_user("technician"))

    assert len(client.get(reverse("device-list"), {"page_size": 2}).json()["results"]) == 2
    # Asking for 10,000 at once gets at most 200: no client can download everything.
    with patch("core.pagination.StandardPagination.max_page_size", 3):
        assert len(client.get(reverse("device-list"), {"page_size": 10000}).json()["results"]) == 3


@pytest.mark.django_db
def test_active_filter(client_for, make_user):
    make_device("NOW")
    make_device("OLD", is_active=False)
    client = client_for(make_user("technician"))

    def names(**params):
        return [d["hostname"] for d in client.get(reverse("device-list"), params).json()["results"]]

    assert names(active="true") == ["NOW"]
    assert names(active="false") == ["OLD"]
    assert names() == ["NOW", "OLD"]


@pytest.mark.django_db
def test_page_past_the_end_is_a_404(client_for, make_user):
    make_device()
    client = client_for(make_user("technician"))
    assert client.get(reverse("device-list"), {"page": 9}).status_code == 404
