"""
Checks every enabled rule against every active device. Run by the scheduler
every minute.

For each (rule, device) pair the answer is one of three things:

    True   the problem is there    -> open an incident + ticket (if not already open)
    False  the problem is gone     -> close the incident (+ resolve its ticket)
    None   we can't tell           -> do nothing

"Can't tell" matters: if a device is offline, its last disk reading is old.
We must NOT decide "disk problem fixed!" just because the device went quiet.
"""
import logging
from dataclasses import dataclass, field
from datetime import timedelta

from django.db import transaction
from django.db.models import Max, Min
from django.utils import timezone

from devices.health import Thresholds, human_duration
from devices.models import Device
from tickets import services as ticket_services
from tickets.models import Ticket

from .models import AlertIncident, AlertRule

log = logging.getLogger(__name__)


@dataclass
class RunResult:
    opened: list = field(default_factory=list)  # AlertIncidents that just started
    cleared: list = field(default_factory=list)  # AlertIncidents that just ended


def check_condition(rule: AlertRule, device: Device, now) -> tuple[bool | None, str]:
    """Does `device` match `rule` right now? Returns (answer, human-readable detail)."""
    if rule.metric == AlertRule.Metric.OFFLINE:
        # A device that never checked in has been silent since it enrolled.
        silent_since = device.last_seen_at or device.enrolled_at
        silent_for = now - silent_since
        detail = f"Last check-in: {silent_since:%Y-%m-%d %H:%M} UTC"
        return silent_for >= timedelta(hours=rule.threshold), detail

    # Metric rules (disk / cpu / ram) need fresh data.
    snapshot = device.latest_snapshot
    offline_after = timedelta(seconds=Thresholds.from_settings().offline_after_seconds)
    if snapshot is None or device.last_seen_at is None or now - device.last_seen_at > offline_after:
        return None, "No recent data"

    if rule.metric in (*AlertRule.YES_NO_METRICS, AlertRule.Metric.UPDATES_OVERDUE):
        return check_security(rule, device)

    value = getattr(snapshot, rule.metric)
    label = AlertRule.Metric(rule.metric).label.replace(" (%)", "")
    if value < rule.threshold:
        return False, f"{label} is {value:.0f}%"
    if not rule.sustained_minutes:
        return True, f"{label} is {value:.0f}%"

    # Sustained: every reading in the window must be over the threshold, and the
    # device must have been reporting since before the window started.
    window_start = now - timedelta(minutes=rule.sustained_minutes)
    has_history = device.snapshots.filter(received_at__lte=window_start).exists()
    stats = device.snapshots.filter(received_at__gt=window_start).aggregate(
        lowest=Min(rule.metric), highest=Max(rule.metric)
    )
    if not has_history or stats["lowest"] is None:
        return None, "Not enough history yet"
    if stats["lowest"] < rule.threshold:
        return False, f"{label} dipped to {stats['lowest']:.0f}% in the last few minutes"
    duration = human_duration(rule.sustained_minutes * 60)
    detail = (
        f"{label} has been between {stats['lowest']:.0f}% and {stats['highest']:.0f}% "
        f"for {duration}"
    )
    return True, detail


def check_security(rule: AlertRule, device: Device) -> tuple[bool | None, str]:
    """Security rules. An unanswered check (None) is "can't tell", never a problem."""
    if rule.metric == AlertRule.Metric.ANTIVIRUS_OFF:
        value = device.antivirus_enabled
        if value is None:
            return None, "Antivirus status unknown"
        return (not value), "Antivirus is off" if not value else "Antivirus is on"
    if rule.metric == AlertRule.Metric.NOT_ENCRYPTED:
        value = device.disk_encrypted
        if value is None:
            return None, "Encryption status unknown"
        return (not value), "Disk is not encrypted" if not value else "Disk is encrypted"
    days = device.days_since_update
    if days is None:
        return None, "Update history unknown"
    return days >= rule.threshold, f"Last update installed {days} days ago"


def run_alert_rules(now=None, rules=None) -> RunResult:
    now = now or timezone.now()
    result = RunResult()
    rules = rules if rules is not None else AlertRule.objects.filter(enabled=True)
    devices = list(Device.objects.filter(is_active=True).select_related("latest_snapshot"))

    for rule in rules:
        # Load this rule's active incidents once, instead of one query per device.
        active = {
            incident.device_id: incident
            for incident in rule.incidents.filter(cleared_at__isnull=True).select_related(
                "ticket"
            )
        }
        for device in devices:
            matches, detail = check_condition(rule, device, now)
            incident = active.get(device.pk)
            if matches and incident is None:
                result.opened.append(_open_incident(rule, device, detail, now))
            elif matches is False and incident is not None:
                _clear_incident(incident, detail, now)
                result.cleared.append(incident)
    return result


@transaction.atomic
def _open_incident(rule, device, detail, now) -> AlertIncident:
    ticket = ticket_services.create_ticket(
        title=f"{rule.name}: {device.hostname}",
        description=(
            f"Automatic ticket from the rule \"{rule.name}\".\n"
            f"Condition: {rule.condition_text}\n"
            f"Detected: {detail}\n\n{rule.description}"
        ).strip(),
        device=device,  # also freezes the device's health onto the ticket
        priority=rule.priority,
        category=rule.category,
        source=Ticket.Source.AUTOMATIC,
    )
    log.info("Rule %r matched %s: opened %s", rule.name, device.hostname, ticket.reference)
    return AlertIncident.objects.create(rule=rule, device=device, ticket=ticket, opened_at=now)


@transaction.atomic
def _clear_incident(incident, detail, now) -> None:
    incident.cleared_at = now
    incident.save(update_fields=["cleared_at"])
    ticket = incident.ticket
    if not (incident.rule.auto_resolve and ticket and ticket.is_open):
        return
    ticket_services.add_comment(
        ticket, author=None, body=f"Problem cleared automatically: {detail}."
    )
    ticket.refresh_from_db()
    if ticket.is_open:
        ticket_services.update_ticket(ticket, actor=None, status=Ticket.Status.RESOLVED)
    log.info("Rule %r cleared on %s: resolved %s",
             incident.rule.name, incident.device.hostname, ticket.reference)
