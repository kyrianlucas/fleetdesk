"""
Reads this computer's health using psutil.

psutil hides the differences between Windows, macOS and Linux, so the same
call (e.g. `psutil.virtual_memory()`) works everywhere. The few things psutil
doesn't cover (OS name, which disk is "the system disk") are handled per OS here.
"""
import os
import platform
import socket
import sys
import time
from datetime import UTC, datetime

import psutil

from . import __version__


def detect_platform() -> str:
    """Return the platform name the server expects: windows, macos or linux."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def os_version() -> str:
    """A human-friendly OS name, e.g. 'Windows 11 Professional (build 10.0.26200)'."""
    system = detect_platform()
    if system == "windows":
        edition = platform.win32_edition() or ""
        name = " ".join(part for part in ["Windows", platform.release(), edition] if part)
        return f"{name} (build {platform.version()})"
    if system == "macos":
        return f"macOS {platform.mac_ver()[0]}"
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME") or "Linux"
    except OSError:
        return f"Linux {platform.release()}"


def system_disk_path() -> str:
    """The disk the OS is installed on: usually C:\\ on Windows and / elsewhere."""
    if detect_platform() == "windows":
        return os.environ.get("SystemDrive", "C:") + "\\"
    return "/"


def logged_in_user() -> str:
    """The user signed in at the computer, or '' if nobody is."""
    try:
        sessions = psutil.users()
    except Exception:  # some locked-down systems refuse to list sessions
        return ""
    return sessions[0].name if sessions else ""


def device_info() -> dict:
    """Facts that identify the computer. Sent once, when enrolling."""
    from .hardware import hardware_info  # imported here: hardware.py imports this module

    return {
        "hostname": socket.gethostname(),
        "platform": detect_platform(),
        "os_version": os_version(),
        "agent_version": __version__,
        **hardware_info(),  # manufacturer, hardware_model, serial_number
    }


def collect_snapshot() -> dict:
    """One health report. Field names match the server's check-in API exactly."""
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(system_disk_path())
    return {
        "collected_at": datetime.now(UTC).isoformat(),
        # interval=1: measure CPU over one second (an instant reading would be meaningless).
        "cpu_percent": psutil.cpu_percent(interval=1),
        "ram_percent": memory.percent,
        "ram_total_bytes": memory.total,
        "disk_percent": disk.percent,
        "disk_total_bytes": disk.total,
        "uptime_seconds": max(0, int(time.time() - psutil.boot_time())),
        "os_version": os_version(),
        "logged_in_user": logged_in_user(),
    }
