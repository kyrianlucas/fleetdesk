"""Security checks (antivirus, firewall, encryption, updates) with each OS's tools faked."""
import json
import os
import subprocess
import time
from types import SimpleNamespace

import pytest

from fleetdesk_agent import collector, security
from fleetdesk_agent.agent import Agent
from fleetdesk_agent.security import FIELDS, WINDOWS_SCRIPT, CachedSecurity


def fake_outputs(monkeypatch, outputs):
    """outputs: {first word of the command: stdout}."""
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(stdout=outputs.get(os.path.basename(command[0]), ""))

    monkeypatch.setattr(security.subprocess, "run", fake_run)
    return calls


def test_windows_reads_everything_from_one_powershell_run(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "win32")
    calls = fake_outputs(monkeypatch, {"powershell": json.dumps({
        "antivirus_enabled": True, "antivirus_up_to_date": True, "firewall_enabled": True,
        "disk_encrypted": False, "reboot_pending": False, "days_since_update": 6,
    })})

    info = security.security_info()

    assert info == {"antivirus_enabled": True, "antivirus_up_to_date": True,
                    "firewall_enabled": True, "disk_encrypted": False,
                    "reboot_pending": False, "days_since_update": 6}
    assert len(calls) == 1  # one PowerShell start, not six


def test_windows_script_asks_security_center_not_just_defender():
    """Found on a real PC: Defender is OFF when another antivirus is in charge.
    Asking only Defender would raise a false 'antivirus off' alarm."""
    assert "SecurityCenter2" in WINDOWS_SCRIPT
    assert WINDOWS_SCRIPT.index("SecurityCenter2") < WINDOWS_SCRIPT.index("Get-MpComputerStatus")


def test_windows_missing_answers_are_unknown(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "win32")
    fake_outputs(monkeypatch, {"powershell": json.dumps({"firewall_enabled": True})})

    info = security.security_info()

    assert info["firewall_enabled"] is True
    assert info["disk_encrypted"] is None  # e.g. needs admin rights: unknown, not "off"


def test_macos_filevault_and_firewall(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "darwin")
    fake_outputs(monkeypatch, {
        "fdesetup": "FileVault is On.\n",
        "socketfilterfw": "Firewall is disabled. (State = 0)\n",
    })

    info = security.security_info()

    assert info["disk_encrypted"] is True
    assert info["firewall_enabled"] is False
    assert info["antivirus_enabled"] is None  # not checked on macOS


def test_linux_reboot_required_and_luks(monkeypatch, tmp_path):
    (tmp_path / "var/lib/dpkg").mkdir(parents=True)
    (tmp_path / "var/run").mkdir(parents=True)
    (tmp_path / "var/run/reboot-required").touch()
    history = tmp_path / "var/log/apt/history.log"
    history.parent.mkdir(parents=True)
    history.touch()
    ten_days_ago = time.time() - 10 * 86400
    os.utime(history, (ten_days_ago, ten_days_ago))
    fake_outputs(monkeypatch, {"lsblk": "disk\npart\ncrypt\nlvm\n"})

    info = security._linux(root=tmp_path)

    assert info == {"reboot_pending": True, "days_since_update": 10, "disk_encrypted": True}


def test_linux_without_encryption(monkeypatch, tmp_path):
    fake_outputs(monkeypatch, {"lsblk": "disk\npart\n"})
    assert security._linux(root=tmp_path) == {"disk_encrypted": False}


@pytest.mark.parametrize("error", [FileNotFoundError("no powershell"),
                                   subprocess.TimeoutExpired("powershell", 60)])
def test_failures_mean_unknown_never_a_crash(monkeypatch, error):
    monkeypatch.setattr(collector.sys, "platform", "win32")

    def broken(*args, **kwargs):
        raise error

    monkeypatch.setattr(security.subprocess, "run", broken)
    assert security.security_info() == {field: None for field in FIELDS}


def test_wrong_types_are_ignored(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "win32")
    fake_outputs(monkeypatch, {"powershell": json.dumps({
        "antivirus_enabled": "yes", "days_since_update": -4,
    })})
    info = security.security_info()
    assert info["antivirus_enabled"] is None
    assert info["days_since_update"] is None


def test_cached_security_runs_the_slow_check_at_most_hourly():
    runs = []
    now = [0.0]
    cached = CachedSecurity(check=lambda: runs.append(1) or {"disk_encrypted": True},
                            interval=3600, clock=lambda: now[0])

    cached()
    now[0] = 1800
    cached()
    assert len(runs) == 1  # still fresh
    now[0] = 3600
    result = cached()
    assert len(runs) == 2
    assert result["disk_encrypted"] is True
    assert "checked_at" in result


def test_agent_sends_security_with_its_checkin(tmp_path):
    sent = []

    class Client:
        def checkin(self, key, report):
            sent.append(report)
            return {}

    from fleetdesk_agent.state import AgentState, StateStore

    store = StateStore(tmp_path)
    store.save(AgentState(device_id="d", device_key="k"))
    agent = Agent(client=Client(), store=store, collect=lambda: {"cpu_percent": 1},
                  sleep=lambda s: None, security=lambda: {"disk_encrypted": False})

    agent.run(max_cycles=1)

    assert sent[0]["security"] == {"disk_encrypted": False}


def test_real_machine_security_check_does_not_crash():
    """No fakes. On CI this runs on Windows, macOS and Linux."""
    info = security.security_info()
    assert set(info) == set(FIELDS)
