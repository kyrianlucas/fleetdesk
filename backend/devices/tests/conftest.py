import pytest
from rest_framework.test import APIClient

from devices.models import Device, EnrollmentToken


@pytest.fixture
def enrollment(db):
    """A usable enrollment token. Returns (token_object, raw_token_string)."""
    return EnrollmentToken.create_token(name="Library laptops")


@pytest.fixture
def device_and_key(db):
    """An enrolled device. Returns (device, raw_device_key)."""
    return Device.create_with_key(hostname="LIB-PC-01", platform=Device.Platform.WINDOWS)


@pytest.fixture
def agent_client():
    """An API client that talks like an agent: `agent_client(raw_key)`."""

    def _agent_client(raw_key):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Device {raw_key}")
        return client

    return _agent_client


@pytest.fixture
def snapshot_payload():
    return {
        "cpu_percent": 23.5,
        "ram_percent": 61.0,
        "ram_total_bytes": 16 * 1024**3,
        "disk_percent": 72.4,
        "disk_total_bytes": 512 * 1024**3,
        "uptime_seconds": 3600 * 5,
        "os_version": "Windows 11 Pro 23H2",
        "logged_in_user": "jdoe",
    }
