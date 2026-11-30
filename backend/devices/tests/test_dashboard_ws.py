"""
The live dashboard WebSocket (ws://.../ws/dashboard/).

These tests are `async` because WebSockets are async. They use a real
(transactional) test database, because the consumer reads it from another thread.
"""
import pytest
import pytest_asyncio
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.db import connections
from rest_framework_simplejwt.tokens import AccessToken

from config.asgi import application
from devices.consumers import CLOSE_FORBIDDEN, CLOSE_UNAUTHENTICATED
from devices.realtime import broadcast_device

pytestmark = [pytest.mark.asyncio, pytest.mark.django_db(transaction=True)]

SAME_SITE = [(b"origin", b"http://localhost:5173")]


@pytest_asyncio.fixture(autouse=True)
async def _close_worker_thread_db_connections():
    # The consumer reads the database from a helper thread. Close that thread's
    # connection after each test, so the test database can be cleaned up.
    yield
    await database_sync_to_async(connections.close_all)()


def dashboard(headers=SAME_SITE):
    return WebsocketCommunicator(application, "/ws/dashboard/", headers=headers)


async def token_for(make_user, role):
    user = await database_sync_to_async(make_user)(role)
    return str(AccessToken.for_user(user))


async def assert_closed_with(comm, code):
    message = await comm.receive_json_from()
    assert message["type"] == "error"
    assert await comm.receive_output() == {"type": "websocket.close", "code": code}


async def test_technician_receives_snapshot_of_all_active_devices(make_user, device_and_key):
    token = await token_for(make_user, "technician")
    comm = dashboard()
    connected, _ = await comm.connect()
    assert connected

    await comm.send_json_to({"type": "auth", "token": token})
    message = await comm.receive_json_from()

    assert message["type"] == "snapshot"
    assert [d["hostname"] for d in message["devices"]] == ["LIB-PC-01"]
    assert "key_hash" not in message["devices"][0]
    await comm.disconnect()


async def test_updates_are_pushed_to_connected_dashboards(make_user, device_and_key):
    device, _ = device_and_key
    token = await token_for(make_user, "admin")
    comm = dashboard()
    await comm.connect()
    await comm.send_json_to({"type": "auth", "token": token})
    await comm.receive_json_from()  # the initial snapshot

    await database_sync_to_async(broadcast_device)(device)  # what a check-in does
    update = await comm.receive_json_from()

    assert update["type"] == "device.update"
    assert update["device"]["id"] == str(device.pk)
    await comm.disconnect()


async def test_end_users_are_refused(make_user):
    token = await token_for(make_user, "end_user")
    comm = dashboard()
    await comm.connect()
    await comm.send_json_to({"type": "auth", "token": token})
    await assert_closed_with(comm, CLOSE_FORBIDDEN)


async def test_invalid_token_is_refused():
    comm = dashboard()
    await comm.connect()
    await comm.send_json_to({"type": "auth", "token": "not-a-jwt"})
    await assert_closed_with(comm, CLOSE_UNAUTHENTICATED)


async def test_any_message_before_auth_is_refused():
    comm = dashboard()
    await comm.connect()
    await comm.send_json_to({"type": "ping"})
    await assert_closed_with(comm, CLOSE_UNAUTHENTICATED)


async def test_connection_is_closed_if_no_auth_arrives_in_time(settings):
    settings.DASHBOARD_WS_AUTH_TIMEOUT_SECONDS = 0.1
    comm = dashboard()
    await comm.connect()
    await assert_closed_with(comm, CLOSE_UNAUTHENTICATED)


async def test_ping_pong_after_login(make_user):
    token = await token_for(make_user, "technician")
    comm = dashboard()
    await comm.connect()
    await comm.send_json_to({"type": "auth", "token": token})
    await comm.receive_json_from()

    await comm.send_json_to({"type": "ping"})
    assert await comm.receive_json_from() == {"type": "pong"}
    await comm.disconnect()


async def test_pages_on_other_websites_cannot_connect():
    """Blocks Cross-Site WebSocket Hijacking: evil.example can't open our socket."""
    comm = dashboard(headers=[(b"origin", b"https://evil.example")])
    connected, _ = await comm.connect()
    assert not connected
