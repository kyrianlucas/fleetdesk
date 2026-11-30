"""
The live dashboard WebSocket: ws://<server>/ws/dashboard/

A WebSocket is a connection that stays open, so the server can PUSH updates
to the browser the moment they happen (no refreshing, no asking every second).

Logging in over a WebSocket:
  Browsers can't add an "Authorization" header to a WebSocket. Putting the
  token in the URL (?token=...) is common, but URLs end up in server logs.
  So instead the browser connects, then sends its token as the first message:

      browser -> {"type": "auth", "token": "<JWT access token>"}
      server  -> {"type": "snapshot", "devices": [...]}       (every device, once)
      server  -> {"type": "device.update", "device": {...}}   (from then on, live)

  No valid token within a few seconds = connection closed.

Close codes: 4001 = not logged in, 4003 = logged in but not allowed (end users).
"""
import asyncio

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.conf import settings
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from .models import Device
from .realtime import DASHBOARD_GROUP, device_payload

CLOSE_UNAUTHENTICATED = 4001
CLOSE_FORBIDDEN = 4003


@database_sync_to_async
def user_from_token(raw_token):
    if not isinstance(raw_token, str) or not raw_token:
        return None
    auth = JWTAuthentication()
    try:
        return auth.get_user(auth.get_validated_token(raw_token))  # also rejects inactive users
    except (InvalidToken, TokenError, AuthenticationFailed):
        return None


@database_sync_to_async
def all_active_devices():
    devices = Device.objects.filter(is_active=True).select_related("latest_snapshot")
    return [device_payload(d) for d in devices]


class DashboardConsumer(AsyncJsonWebsocketConsumer):
    authenticated = False
    _timeout_task = None

    async def connect(self):
        await self.accept()
        user = self.scope.get("user")
        if user is not None and user.is_authenticated:
            # Already logged in with a Django session (e.g. via /admin/).
            await self._authorize(user)
        else:
            self._timeout_task = asyncio.create_task(self._close_if_no_auth())

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict):
            return
        if self.authenticated:
            if content.get("type") == "ping":  # lets the browser check the line is alive
                await self.send_json({"type": "pong"})
            return

        if content.get("type") != "auth":
            await self._reject(CLOSE_UNAUTHENTICATED, "Send an auth message first.")
            return
        user = await user_from_token(content.get("token"))
        if user is None:
            await self._reject(CLOSE_UNAUTHENTICATED, "Invalid or expired token.")
            return
        await self._authorize(user)

    async def disconnect(self, code):
        if self._timeout_task:
            self._timeout_task.cancel()
        if self.authenticated:
            await self.channel_layer.group_discard(DASHBOARD_GROUP, self.channel_name)

    # Called by Channels for every {"type": "device.update"} message sent to the group.
    async def device_update(self, event):
        await self.send_json({"type": "device.update", "device": event["device"]})

    # --- helpers -----------------------------------------------------------

    async def _authorize(self, user):
        if not user.is_technician:
            await self._reject(CLOSE_FORBIDDEN, "Technician or admin role required.")
            return
        self.authenticated = True
        if self._timeout_task:
            self._timeout_task.cancel()
        await self.channel_layer.group_add(DASHBOARD_GROUP, self.channel_name)
        await self.send_json({"type": "snapshot", "devices": await all_active_devices()})

    async def _reject(self, code, message):
        await self.send_json({"type": "error", "message": message})
        await self.close(code=code)

    async def _close_if_no_auth(self):
        await asyncio.sleep(settings.DASHBOARD_WS_AUTH_TIMEOUT_SECONDS)
        if not self.authenticated:
            await self._reject(CLOSE_UNAUTHENTICATED, "Authentication timed out.")
