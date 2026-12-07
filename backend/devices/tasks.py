"""
Background jobs, run by the scheduler (`python manage.py run_scheduler`).

Why do we need this? A check-in updates a device's colour, but a device that
has gone OFFLINE never checks in, so nothing would ever turn it red. Something
has to look regularly for devices that have gone quiet. That's this job.
"""
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .health import Thresholds
from .models import Device, HealthSnapshot
from .realtime import broadcast_device

PRUNE_BATCH_SIZE = 5000


def check_offline_devices(now=None) -> list[Device]:
    """Turn silent devices red and announce them. Returns the devices that changed."""
    now = now or timezone.now()
    cutoff = now - timedelta(seconds=Thresholds.from_settings().offline_after_seconds)

    # Only load devices that MIGHT be offline, not the whole fleet.
    candidates = (
        Device.objects.filter(is_active=True)
        .filter(Q(last_seen_at__lt=cutoff) | Q(last_seen_at__isnull=True))
        .select_related("latest_snapshot")
    )
    changed = [device for device in candidates if device.refresh_status(now)]
    for device in changed:
        broadcast_device(device)
    return changed


def prune_old_snapshots(now=None, batch_size=PRUNE_BATCH_SIZE) -> int:
    """
    Delete health reports older than SNAPSHOT_RETENTION_DAYS. Returns how many.

    Why: every device sends ~2,880 reports a day, so 50 devices add ~144,000
    rows a day, forever. The history chart only needs the last 7 days.

    Kept no matter how old:
      - each device's LATEST report (for a device that's been switched off
        for months, it's still the last thing we know about it)
      - tickets are not affected: they keep their own frozen copy of the health

    Deletes in batches, so a big clean-up never locks the table for long.
    """
    now = now or timezone.now()
    cutoff = now - timedelta(days=settings.SNAPSHOT_RETENTION_DAYS)
    latest_ids = Device.objects.exclude(latest_snapshot=None).values("latest_snapshot")
    old = HealthSnapshot.objects.filter(received_at__lt=cutoff).exclude(pk__in=latest_ids)

    deleted = 0
    while True:
        batch = list(old.values_list("pk", flat=True)[:batch_size])
        if not batch:
            return deleted
        deleted += HealthSnapshot.objects.filter(pk__in=batch).delete()[0]
