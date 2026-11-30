"""
Talks to the FleetDesk server over HTTP(S).

Every problem is turned into one of a few clear error types, so the main loop
can decide what to do:
  TemporaryError       -> network down, server busy or crashed: wait and retry
  ReportRejected       -> the server didn't like this one report: log it, carry on
  DeviceKeyRejected    -> our key was revoked: stop (don't hammer the server)
  EnrollmentRejected   -> bad/expired enrollment token: stop and tell the human
"""
import requests

from . import __version__

DEFAULT_TIMEOUT = 10  # seconds. Never wait forever on a dead network.


class AgentError(Exception):
    """Base class for all agent errors."""


class TemporaryError(AgentError):
    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class ReportRejected(AgentError):
    pass


class DeviceKeyRejected(AgentError):
    pass


class EnrollmentRejected(AgentError):
    pass


def _detail(response: requests.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:200]
    return str(body.get("detail", body)) if isinstance(body, dict) else str(body)


def _retry_after(response: requests.Response) -> float | None:
    try:
        return float(response.headers.get("Retry-After", ""))
    except ValueError:
        return None


class ApiClient:
    def __init__(self, server_url: str, timeout: float = DEFAULT_TIMEOUT, session=None):
        self.server_url = server_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = f"FleetDesk-Agent/{__version__}"

    def _post(self, path: str, payload: dict, headers: dict | None = None) -> requests.Response:
        url = f"{self.server_url}{path}"
        try:
            response = self.session.post(url, json=payload, headers=headers, timeout=self.timeout)
        except requests.RequestException as exc:
            raise TemporaryError(f"Cannot reach server at {self.server_url}: {exc}") from exc

        if response.status_code == 429:
            raise TemporaryError("Server says we're sending too fast", _retry_after(response))
        if response.status_code >= 500:
            raise TemporaryError(f"Server error (HTTP {response.status_code})")
        return response

    def enroll(self, enrollment_token: str, info: dict) -> dict:
        """Trade an enrollment token for a device id + device key."""
        response = self._post("/api/agent/enroll/", {"enrollment_token": enrollment_token, **info})
        if response.status_code in (400, 401, 403):
            raise EnrollmentRejected(f"Enrollment refused: {_detail(response)}")
        if response.status_code != 201:
            raise AgentError(f"Unexpected enrollment response (HTTP {response.status_code})")
        return response.json()

    def checkin(self, device_key: str, snapshot: dict) -> dict:
        """Send one health report."""
        response = self._post(
            "/api/agent/checkin/", snapshot, headers={"Authorization": f"Device {device_key}"}
        )
        if response.status_code in (401, 403):
            raise DeviceKeyRejected(f"Device key rejected: {_detail(response)}")
        if response.status_code == 400:
            raise ReportRejected(f"Server rejected the report: {_detail(response)}")
        if response.status_code != 201:
            raise AgentError(f"Unexpected check-in response (HTTP {response.status_code})")
        return response.json()
