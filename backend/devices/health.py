"""
The green / yellow / red rules.

    RED     device is offline (no check-in for 2 minutes), or disk >= 90% full
    YELLOW  disk >= 80%, CPU >= 85% or RAM >= 90%
    GREEN   everything else

All numbers come from settings (and so from .env), so an IT team can tune them.

`evaluate()` is a "pure function": it only looks at its inputs and returns a
result, no database. That makes the rules very easy to test.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings

GREEN, YELLOW, RED = "green", "yellow", "red"
_SEVERITY = {GREEN: 0, YELLOW: 1, RED: 2}


@dataclass(frozen=True)
class Thresholds:
    cpu_warn: float = 85
    ram_warn: float = 90
    disk_warn: float = 80
    disk_critical: float = 90
    offline_after_seconds: int = 120
    update_max_days: int = 30  # yellow when no OS update was installed for longer

    @classmethod
    def from_settings(cls) -> "Thresholds":
        return cls(**settings.HEALTH_THRESHOLDS)


def _reason(code: str, level: str, message: str) -> dict:
    # `code` is for programs (Phase 6 auto-tickets), `message` is for humans.
    return {"code": code, "level": level, "message": message}


def human_duration(seconds: int) -> str:
    for unit_seconds, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= unit_seconds and seconds % unit_seconds == 0:
            count = seconds // unit_seconds
            return f"{count} {unit}{'s' if count != 1 else ''}"
    return f"{seconds} seconds"


def security_reasons(security: dict | None, t: Thresholds) -> list[dict]:
    """
    Problems from the agent's security checks. A value of None means "couldn't
    check" (e.g. needs admin rights, or not possible on this OS) and is never
    reported as a problem.

      antivirus off                  -> RED (the one a school must never ignore)
      definitions old, firewall off,
      disk not encrypted, restart
      needed, updates overdue        -> YELLOW
    """
    if not security:
        return []
    reasons = []
    if security.get("antivirus_enabled") is False:
        reasons.append(_reason("antivirus_off", RED, "Antivirus protection is off"))
    elif security.get("antivirus_up_to_date") is False:
        reasons.append(_reason("antivirus_outdated", YELLOW, "Virus definitions are out of date"))
    if security.get("firewall_enabled") is False:
        reasons.append(_reason("firewall_off", YELLOW, "Firewall is off"))
    if security.get("disk_encrypted") is False:
        reasons.append(_reason("not_encrypted", YELLOW, "Disk is not encrypted"))
    if security.get("reboot_pending") is True:
        reasons.append(_reason("reboot_pending", YELLOW, "Restart needed to finish updates"))
    days = security.get("days_since_update")
    if days is not None and days > t.update_max_days:
        reasons.append(_reason(
            "updates_overdue", YELLOW,
            f"No updates installed for {days} days (yellow after {t.update_max_days})",
        ))
    return reasons


def evaluate(
    *, last_seen_at: datetime | None, snapshot, now: datetime, thresholds: Thresholds | None = None,
    security: dict | None = None,
) -> tuple[str, list[dict]]:
    """Return (status, reasons) for one device."""
    t = thresholds or Thresholds.from_settings()

    if last_seen_at is None:
        return RED, [_reason("never_seen", RED, "Has never checked in")]
    if now - last_seen_at > timedelta(seconds=t.offline_after_seconds):
        # Old metrics would be misleading, so "offline" is the only reason we report.
        message = f"No check-in for over {human_duration(t.offline_after_seconds)}"
        return RED, [_reason("offline", RED, message)]

    reasons = []
    if snapshot is not None:
        disk = snapshot.disk_percent
        if disk >= t.disk_critical:
            reasons.append(_reason(
                "disk_critical", RED, f"Disk {disk:.0f}% full (red at {t.disk_critical:.0f}%)"
            ))
        elif disk >= t.disk_warn:
            reasons.append(_reason(
                "disk_high", YELLOW, f"Disk {disk:.0f}% full (yellow at {t.disk_warn:.0f}%)"
            ))
        cpu, ram = snapshot.cpu_percent, snapshot.ram_percent
        if cpu >= t.cpu_warn:
            reasons.append(_reason(
                "cpu_high", YELLOW, f"CPU at {cpu:.0f}% (yellow at {t.cpu_warn:.0f}%)"
            ))
        if ram >= t.ram_warn:
            reasons.append(_reason(
                "ram_high", YELLOW, f"RAM at {ram:.0f}% (yellow at {t.ram_warn:.0f}%)"
            ))
    reasons += security_reasons(security, t)

    # The device's colour is its worst reason (or green if there are none).
    status = max((r["level"] for r in reasons), key=_SEVERITY.__getitem__, default=GREEN)
    return status, reasons
