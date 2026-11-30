"""
Background jobs, run by the scheduler (`python manage.py run_scheduler`).

Why do we need this? A check-in updates a device's colour, but a device that
has gone OFFLINE never checks in, so nothing would ever turn it red. Something
has to look regularly for devices that have gone quiet. That's this job.
"""
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .health import Thresholds
from .models import Device
from .realtime import broadcast_device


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
