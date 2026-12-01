"""Reading manufacturer / model / serial, with each OS's tools faked."""
import json
import subprocess
from types import SimpleNamespace

import pytest

from fleetdesk_agent import collector, hardware


def fake_command_output(monkeypatch, stdout):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(stdout=stdout)

    monkeypatch.setattr(hardware.subprocess, "run", fake_run)
    return calls


def test_windows_reads_wmi_through_powershell(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "win32")
    calls = fake_command_output(
        monkeypatch,
        json.dumps({"manufacturer": "Dell Inc.", "model": "Latitude 5440", "serial": "7XK2LM3"}),
    )

    info = hardware.hardware_info()

    assert info == {"manufacturer": "Dell Inc.", "hardware_model": "Latitude 5440",
                    "serial_number": "7XK2LM3"}
    assert calls[0][0] == "powershell"


def test_macos_reads_system_profiler(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "darwin")
    fake_command_output(monkeypatch, json.dumps({"SPHardwareDataType": [
        {"machine_name": "MacBook Air", "machine_model": "Mac15,12",
         "serial_number": "C02XYZ123ABC"}
    ]}))

    assert hardware.hardware_info() == {
        "manufacturer": "Apple", "hardware_model": "MacBook Air", "serial_number": "C02XYZ123ABC"
    }


def test_linux_reads_dmi_files(monkeypatch, tmp_path):
    monkeypatch.setattr(collector.sys, "platform", "linux")
    (tmp_path / "sys_vendor").write_text("LENOVO\n")
    (tmp_path / "product_name").write_text("ThinkPad T14 Gen 4\n")
    # product_serial missing: on real Linux it's usually readable by root only.
    monkeypatch.setattr(hardware, "DMI_DIR", tmp_path)

    assert hardware.hardware_info() == {
        "manufacturer": "LENOVO", "hardware_model": "ThinkPad T14 Gen 4", "serial_number": ""
    }


@pytest.mark.parametrize("junk", ["To be filled by O.E.M.", "Default string", "0", "  ", None])
def test_placeholder_values_are_treated_as_unknown(junk):
    assert hardware.clean(junk) == ""


def test_real_values_are_kept_and_trimmed():
    assert hardware.clean("  PF3ABC12 ") == "PF3ABC12"


@pytest.mark.parametrize(
    "error",
    [FileNotFoundError("powershell not found"),
     subprocess.TimeoutExpired(cmd="powershell", timeout=15),
     subprocess.CalledProcessError(returncode=1, cmd="powershell")],
)
def test_failures_never_break_enrollment(monkeypatch, error):
    monkeypatch.setattr(collector.sys, "platform", "win32")

    def broken(*args, **kwargs):
        raise error

    monkeypatch.setattr(hardware.subprocess, "run", broken)

    assert hardware.hardware_info() == {
        "manufacturer": "", "hardware_model": "", "serial_number": ""
    }


def test_garbage_output_never_breaks_enrollment(monkeypatch):
    monkeypatch.setattr(collector.sys, "platform", "win32")
    fake_command_output(monkeypatch, "this is not json")
    assert hardware.hardware_info()["serial_number"] == ""


def test_real_machine_does_not_crash():
    """No fakes. On CI this runs on Windows, macOS and Linux."""
    info = hardware.hardware_info()
    assert set(info) == {"manufacturer", "hardware_model", "serial_number"}
    assert all(isinstance(value, str) for value in info.values())
