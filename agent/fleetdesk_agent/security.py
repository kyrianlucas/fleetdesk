"""
Security checks: the questions an IT team asks about every school computer.

  antivirus_enabled      is real-time antivirus protection on?
  antivirus_up_to_date   are its virus definitions fresh (updated in the last 3 days)?
  firewall_enabled       is the firewall on (for every network profile)?
  disk_encrypted         is the system disk encrypted (BitLocker / FileVault / LUKS)?
                         Matters if a laptop with student data is lost or stolen.
  reboot_pending         is a restart needed to finish installing updates?
  days_since_update      how many days since the last OS update was installed?

Each value is True/False/a number, or None when it can't be checked (for example
a check that needs admin rights, or one that doesn't exist on this OS). None
means "unknown", and the server never treats unknown as a problem.

These checks are slower than reading CPU and RAM (Windows asks PowerShell), so
the agent runs them once an hour, not every 30 seconds.
"""
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path

from .collector import detect_platform

TIMEOUT_SECONDS = 60
FIELDS = (
    "antivirus_enabled",
    "antivirus_up_to_date",
    "firewall_enabled",
    "disk_encrypted",
    "reboot_pending",
    "days_since_update",
)

# One PowerShell run that answers everything on Windows. Every check is in its
# own try/catch: if one fails (e.g. no permission) the others still answer.
WINDOWS_SCRIPT = r"""
$r = @{}
# Antivirus: ask Windows Security Center about EVERY installed product, not just
# Defender (Defender turns itself off when another antivirus is in charge).
# productState, 2nd byte: 0x10/0x11 = real-time protection on; 3rd byte: 0x00 = up to date.
try {
  $products = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntivirusProduct -ErrorAction Stop)
  $on = @($products | Where-Object { (($_.productState -shr 8) -band 0x10) -ne 0 })
  $r.antivirus_enabled = $on.Count -gt 0
  if ($on.Count -gt 0) { $r.antivirus_up_to_date = -not ($on | Where-Object { ($_.productState -band 0xFF) -ne 0 }) }
} catch {
  # Windows Server has no Security Center: fall back to Defender.
  try {
    $mp = Get-MpComputerStatus -ErrorAction Stop
    $r.antivirus_enabled = [bool]$mp.RealTimeProtectionEnabled
    if ($mp.AntivirusSignatureLastUpdated) { $r.antivirus_up_to_date = ((Get-Date) - $mp.AntivirusSignatureLastUpdated).TotalDays -lt 3 }
  } catch {}
}
try {
  $profiles = @(Get-NetFirewallProfile -ErrorAction Stop)
  $r.firewall_enabled = -not ($profiles | Where-Object { -not $_.Enabled })
} catch {}
# BitLocker: Windows Explorer's own property works WITHOUT admin rights and is fast:
# 1 = protection on, 2 = off. Only if that is unclear, try the (admin-only) cmdlet.
try {
  $v = (New-Object -ComObject Shell.Application).NameSpace("$env:SystemDrive\").Self.ExtendedProperty('System.Volume.BitLockerProtection')
  if ($v -eq 1) { $r.disk_encrypted = $true } elseif ($v -eq 2) { $r.disk_encrypted = $false }
} catch {}
if ($null -eq $r.disk_encrypted) {
  try { $r.disk_encrypted = ((Get-BitLockerVolume -MountPoint $env:SystemDrive -ErrorAction Stop).ProtectionStatus -eq 'On') } catch {}
}
$r.reboot_pending = (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending') -or (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired')
try {
  $last = Get-HotFix -ErrorAction Stop | Where-Object { $_.InstalledOn } | Sort-Object InstalledOn -Descending | Select-Object -First 1
  if ($last) { $r.days_since_update = [int]((Get-Date) - $last.InstalledOn).TotalDays }
} catch {}
$r | ConvertTo-Json -Compress
"""


def _run(command: list[str]) -> str:
    return subprocess.run(
        command, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=False
    ).stdout


def _windows() -> dict:
    output = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_SCRIPT])
    return json.loads(output or "{}")


def _macos() -> dict:
    result = {}
    filevault = _run(["fdesetup", "status"])
    if "FileVault is On" in filevault:
        result["disk_encrypted"] = True
    elif "FileVault is Off" in filevault:
        result["disk_encrypted"] = False
    firewall = _run(["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"])
    if "enabled" in firewall:
        result["firewall_enabled"] = True
    elif "disabled" in firewall:
        result["firewall_enabled"] = False
    return result  # antivirus (XProtect) and pending updates: left unknown


def _linux(root: Path = Path("/")) -> dict:
    result = {}
    if (root / "var/lib/dpkg").exists():  # Debian / Ubuntu
        result["reboot_pending"] = (root / "var/run/reboot-required").exists()
        history = root / "var/log/apt/history.log"
        if history.exists():
            age = time.time() - history.stat().st_mtime
            result["days_since_update"] = int(age // 86400)
    devices = _run(["lsblk", "--noheadings", "--output", "TYPE"])
    if devices.strip():
        result["disk_encrypted"] = "crypt" in devices.split()
    return result


READERS = {"windows": _windows, "macos": _macos, "linux": _linux}


def security_info() -> dict:
    """All checks for this computer. Unknown values are None. Never raises."""
    try:
        raw = READERS[detect_platform()]()
    except Exception:  # missing tool, timeout, odd output: everything unknown
        raw = {}
    info = {}
    for field in FIELDS:
        value = raw.get(field)
        if field == "days_since_update":
            info[field] = int(value) if isinstance(value, (int, float)) and value >= 0 else None
        else:
            info[field] = value if isinstance(value, bool) else None
    return info


class CachedSecurity:
    """Run the (slow) checks at most once per `interval` seconds."""

    def __init__(self, check=security_info, interval: float = 3600, clock=time.monotonic):
        self.check = check
        self.interval = interval
        self.clock = clock
        self._value = None
        self._taken_at = None

    def __call__(self) -> dict:
        now = self.clock()
        if self._taken_at is None or now - self._taken_at >= self.interval:
            self._value = self.check()
            self._value["checked_at"] = datetime.now().astimezone().isoformat()
            self._taken_at = now
        return self._value
