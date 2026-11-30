"""
Pushing live updates to dashboards.

Every open dashboard joins a Channels "group" called `dashboard`. When a device
changes, we send ONE message to the group, and Channels (via Redis) delivers
it to every browser in it. Redis is what lets this work even when several
server processes are running.
"""
import json
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from rest_framework.renderers import JSONRenderer

log = logging.getLogger(__name__)

DASHBOARD_GROUP = "dashboard"


def device_payload(device) -> dict:
    """The device as plain JSON-friendly data (same shape as the REST API)."""
    from .serializers import DeviceSerializer

    # Render to JSON and back: turns UUIDs, dates etc. into plain strings.
    return json.loads(JSONRenderer().render(DeviceSerializer(device).data))


def broadcast_device(device) -> None:
    """Tell every open dashboard about this device's new state.

    Never raises: if Redis is down, live updates pause, but agents' check-ins
    must keep working.
    """
    try:
        async_to_sync(get_channel_layer().group_send)(
            DASHBOARD_GROUP, {"type": "device.update", "device": device_payload(device)}
        )
    except Exception:
        log.exception("Could not broadcast update for device %s", device.pk)
