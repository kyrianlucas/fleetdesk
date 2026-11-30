"""The HTTP client, tested against a fake server (the `responses` library)."""
import pytest
import requests
import responses

from fleetdesk_agent.client import (
    ApiClient,
    DeviceKeyRejected,
    EnrollmentRejected,
    ReportRejected,
    TemporaryError,
)

SERVER = "https://fleetdesk.test"
ENROLL = f"{SERVER}/api/agent/enroll/"
CHECKIN = f"{SERVER}/api/agent/checkin/"
INFO = {"hostname": "LIB-PC-01", "platform": "windows", "os_version": "Win 11"}


@pytest.fixture
def client():
    return ApiClient(SERVER + "/")  # trailing slash is handled


@responses.activate
def test_enroll_success_sends_token_and_device_info(client):
    responses.post(ENROLL, status=201, json={"device_id": "d1", "device_key": "fdd_k"})

    result = client.enroll("fde_token", INFO)

    assert result["device_key"] == "fdd_k"
    sent = responses.calls[0].request
    assert b'"enrollment_token": "fde_token"' in sent.body
    assert b'"hostname": "LIB-PC-01"' in sent.body
    assert sent.headers["User-Agent"].startswith("FleetDesk-Agent/")


@responses.activate
def test_enroll_with_bad_token_raises_enrollment_rejected(client):
    responses.post(ENROLL, status=403, json={"detail": "Invalid, expired or used-up token."})

    with pytest.raises(EnrollmentRejected, match="expired"):
        client.enroll("fde_bad", INFO)


@responses.activate
def test_checkin_sends_device_key_header(client):
    responses.post(CHECKIN, status=201, json={"status": "ok"})

    client.checkin("fdd_mykey", {"cpu_percent": 5})

    assert responses.calls[0].request.headers["Authorization"] == "Device fdd_mykey"


@responses.activate
def test_revoked_key_raises_device_key_rejected(client):
    responses.post(CHECKIN, status=401, json={"detail": "Invalid or revoked device key."})

    with pytest.raises(DeviceKeyRejected):
        client.checkin("fdd_old", {})


@responses.activate
def test_bad_report_raises_report_rejected(client):
    responses.post(CHECKIN, status=400, json={"cpu_percent": ["Ensure this value <= 100."]})

    with pytest.raises(ReportRejected, match="cpu_percent"):
        client.checkin("fdd_k", {"cpu_percent": 900})


@responses.activate
def test_rate_limit_is_temporary_and_respects_retry_after(client):
    responses.post(CHECKIN, status=429, headers={"Retry-After": "42"})

    with pytest.raises(TemporaryError) as excinfo:
        client.checkin("fdd_k", {})
    assert excinfo.value.retry_after == 42


@responses.activate
def test_server_crash_is_temporary(client):
    responses.post(CHECKIN, status=502)

    with pytest.raises(TemporaryError, match="502"):
        client.checkin("fdd_k", {})


@responses.activate
def test_network_down_is_temporary(client):
    responses.post(CHECKIN, body=requests.ConnectionError("network unreachable"))

    with pytest.raises(TemporaryError, match="Cannot reach server"):
        client.checkin("fdd_k", {})
