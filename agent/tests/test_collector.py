import time
from collections import namedtuple

import pytest

from fleetdesk_agent import collector

# The exact fields the server's /api/agent/checkin/ endpoint accepts.
SERVER_CHECKIN_FIELDS = {
    "collected_at",
    "cpu_percent",
    "ram_percent",
    "ram_total_bytes",
    "disk_percent",
    "disk_total_bytes",
    "uptime_seconds",
    "os_version",
    "logged_in_user",
}

Memory = namedtuple("Memory", "total percent")
Disk = namedtuple("Disk", "total percent")
Session = namedtuple("Session", "name")


@pytest.fixture
def fake_psutil(monkeypatch):
    """Replace psutil with predictable values."""
    ps = collector.psutil
    monkeypatch.setattr(ps, "virtual_memory", lambda: Memory(total=16_000_000_000, percent=62.5))
    monkeypatch.setattr(ps, "disk_usage", lambda path: Disk(total=500_000_000_000, percent=91.0))
    monkeypatch.setattr(ps, "cpu_percent", lambda interval=None: 37.0)
    monkeypatch.setattr(ps, "boot_time", lambda: time.time() - 7200)
    monkeypatch.setattr(ps, "users", lambda: [Session("jdoe"), Session("admin")])


def test_snapshot_uses_psutil_values(fake_psutil):
    snap = collector.collect_snapshot()

    assert snap["cpu_percent"] == 37.0
    assert snap["ram_percent"] == 62.5
    assert snap["ram_total_bytes"] == 16_000_000_000
    assert snap["disk_percent"] == 91.0
    assert 7190 <= snap["uptime_seconds"] <= 7210
    assert snap["logged_in_user"] == "jdoe"


def test_snapshot_fields_match_the_server_api(fake_psutil):
    """If this fails, the agent and server disagree and check-ins would be rejected."""
    assert set(collector.collect_snapshot()) == SERVER_CHECKIN_FIELDS


def test_no_logged_in_user_gives_empty_string(fake_psutil, monkeypatch):
    monkeypatch.setattr(collector.psutil, "users", lambda: [])
    assert collector.collect_snapshot()["logged_in_user"] == ""


def test_listing_users_failing_does_not_crash(fake_psutil, monkeypatch):
    def boom():
        raise PermissionError("not allowed")

    monkeypatch.setattr(collector.psutil, "users", boom)
    assert collector.logged_in_user() == ""


@pytest.mark.parametrize(
    ("sys_platform", "expected"),
    [("win32", "windows"), ("darwin", "macos"), ("linux", "linux")],
)
def test_detect_platform(monkeypatch, sys_platform, expected):
    monkeypatch.setattr(collector.sys, "platform", sys_platform)
    assert collector.detect_platform() == expected


def test_windows_os_version_and_disk(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "win32")
    monkeypatch.setattr(collector.platform, "release", lambda: "11")
    monkeypatch.setattr(collector.platform, "version", lambda: "10.0.26200")
    monkeypatch.setattr(collector.platform, "win32_edition", lambda: "Professional")
    monkeypatch.setenv("SystemDrive", "D:")

    assert collector.os_version() == "Windows 11 Professional (build 10.0.26200)"
    assert collector.system_disk_path() == "D:\\"


def test_macos_os_version(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "darwin")
    monkeypatch.setattr(collector.platform, "mac_ver", lambda: ("14.5", ("", "", ""), "arm64"))

    assert collector.os_version() == "macOS 14.5"
    assert collector.system_disk_path() == "/"


def test_linux_os_version(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "linux")
    monkeypatch.setattr(
        collector.platform, "freedesktop_os_release", lambda: {"PRETTY_NAME": "Ubuntu 24.04 LTS"}
    )
    assert collector.os_version() == "Ubuntu 24.04 LTS"


def test_linux_without_os_release_file(monkeypatch):
    def missing():
        raise OSError("no /etc/os-release")

    monkeypatch.setattr(collector.sys, "platform", "linux")
    monkeypatch.setattr(collector.platform, "freedesktop_os_release", missing)
    monkeypatch.setattr(collector.platform, "release", lambda: "6.8.0")

    assert collector.os_version() == "Linux 6.8.0"


def test_device_info_has_what_enrollment_needs():
    info = collector.device_info()
    assert set(info) == {
        "hostname", "platform", "os_version", "agent_version",
        "manufacturer", "hardware_model", "serial_number",
    }
    assert info["platform"] in {"windows", "macos", "linux"}


def test_real_computer_snapshot_is_sane():
    """No fakes: read THIS machine. In CI this runs on Windows, macOS and Linux."""
    snap = collector.collect_snapshot()

    for field in ("cpu_percent", "ram_percent", "disk_percent"):
        assert 0 <= snap[field] <= 100, field
    assert snap["ram_total_bytes"] > 0
    assert snap["disk_total_bytes"] > 0
    assert snap["uptime_seconds"] >= 0
    assert snap["os_version"]
