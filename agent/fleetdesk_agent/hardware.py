"""
Reads the computer's manufacturer, model and serial number, so IT doesn't
have to type them in. Each OS keeps this information somewhere different:

  Windows  WMI/CIM, the Windows management database (asked via PowerShell)
  macOS    `system_profiler SPHardwareDataType`
  Linux    files in /sys/class/dmi/id/ (the serial is often readable by root only)

Everything here is "best effort": if something can't be read, that field is
just left empty. Enrollment must never fail because of missing hardware info.
"""
import json
import subprocess
from pathlib import Path

from .collector import detect_platform

TIMEOUT_SECONDS = 15
DMI_DIR = Path("/sys/class/dmi/id")

# Values manufacturers leave in when they don't set a real serial/model.
PLACEHOLDERS = {
    "",
    "0",
    "none",
    "n/a",
    "default string",
    "to be filled by o.e.m.",
    "system serial number",
    "system product name",
    "system manufacturer",
    "not specified",
    "not applicable",
    "123456789",
}

WINDOWS_SCRIPT = (
    "$cs = Get-CimInstance Win32_ComputerSystem; "
    "$bios = Get-CimInstance Win32_BIOS; "
    "@{manufacturer=$cs.Manufacturer; model=$cs.Model; serial=$bios.SerialNumber} "
    "| ConvertTo-Json -Compress"
)


def clean(value) -> str:
    text = str(value or "").strip()
    return "" if text.lower() in PLACEHOLDERS else text[:100]


def _run(command: list[str]) -> str:
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=True
    )
    return result.stdout


def _windows() -> dict:
    data = json.loads(_run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_SCRIPT]
    ))
    return {"manufacturer": data.get("manufacturer"), "hardware_model": data.get("model"),
            "serial_number": data.get("serial")}


def _macos() -> dict:
    data = json.loads(_run(["system_profiler", "SPHardwareDataType", "-json"]))
    hw = data["SPHardwareDataType"][0]
    return {"manufacturer": "Apple",
            "hardware_model": hw.get("machine_name") or hw.get("machine_model"),
            "serial_number": hw.get("serial_number")}


def _linux() -> dict:
    def read(name):
        try:
            return (DMI_DIR / name).read_text().strip()
        except OSError:  # missing, or root-only (product_serial usually is)
            return ""

    return {"manufacturer": read("sys_vendor"), "hardware_model": read("product_name"),
            "serial_number": read("product_serial")}


READERS = {"windows": _windows, "macos": _macos, "linux": _linux}


def hardware_info() -> dict:
    """{'manufacturer': ..., 'hardware_model': ..., 'serial_number': ...} (blank if unknown)."""
    try:
        raw = READERS[detect_platform()]()
    except Exception:  # command missing, timed out, odd output...: carry on without it
        raw = {}
    return {key: clean(raw.get(key)) for key in ("manufacturer", "hardware_model",
                                                 "serial_number")}
