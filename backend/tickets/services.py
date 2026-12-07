"""
The rules for creating and changing tickets.

Everything that changes a ticket goes through these functions, so the rules
(allowed status changes, SLA pausing, history) can't be skipped by accident.
"""
from django.db import transaction
from django.utils import timezone

from . import sla
from .models import Ticket, TicketComment, TicketEvent

Status = Ticket.Status

# Which status can move to which. Anything else is refused.
TRANSITIONS = {
    Status.NEW: {Status.OPEN, Status.ON_HOLD, Status.RESOLVED, Status.CLOSED},
    Status.OPEN: {Status.ON_HOLD, Status.RESOLVED, Status.CLOSED},
    Status.ON_HOLD: {Status.OPEN, Status.RESOLVED, Status.CLOSED},
    Status.RESOLVED: {Status.OPEN, Status.CLOSED},  # OPEN = reopen
    Status.CLOSED: set(),  # final
}


class TicketError(ValueError):
    """A change that breaks the helpdesk rules (shown to the user as a 400 error)."""


def _name(user) -> str:
    return user.username if user else ""


def _label(choices, value) -> str:
    return choices(value).label if value else ""


def freeze_device(device) -> dict | None:
    """A copy of the device's health right now, stored on the ticket."""
    if device is None:
        return None
    snap = device.latest_snapshot
    return {
        "captured_at": timezone.now().isoformat(),
        "hostname": device.hostname,
        "platform": device.platform,
        "os_version": device.os_version,
        "status": device.status,
        "status_reasons": device.status_reasons,
        "last_seen_at": device.last_seen_at.isoformat() if device.last_seen_at else None,
        "security": device.security,  # antivirus, encryption, updates... (None if never checked)
        "metrics": None
        if snap is None
        else {
            "collected_at": snap.collected_at.isoformat(),
            "cpu_percent": snap.cpu_percent,
            "ram_percent": snap.ram_percent,
            "ram_total_bytes": snap.ram_total_bytes,
            "disk_percent": snap.disk_percent,
            "disk_total_bytes": snap.disk_total_bytes,
            "uptime_seconds": snap.uptime_seconds,
            "logged_in_user": snap.logged_in_user,
        },
    }


@transaction.atomic
def create_ticket(
    *,
    title,
    description="",
    requester=None,
    created_by=None,
    device=None,
    category=Ticket.Category.OTHER,
    priority=Ticket.Priority.P3,
    source=Ticket.Source.USER,
) -> Ticket:
    now = timezone.now()
    ticket = Ticket.objects.create(
        title=title,
        description=description,
        requester=requester,
        device=device,
        device_snapshot=freeze_device(device),
        category=category,
        priority=priority,
        source=source,
        created_at=now,
        sla_due_at=sla.compute_due(now, priority),
    )
    TicketEvent.objects.create(
        ticket=ticket, actor=created_by or requester, field="created", new_value=ticket.title
    )
    return ticket


@transaction.atomic
def update_ticket(ticket: Ticket, *, actor, **changes) -> Ticket:
    """Apply staff changes (status, priority, assignee, category, title, device)."""
    if ticket.status == Status.CLOSED:
        raise TicketError("Closed tickets can't be changed.")
    now = timezone.now()
    events = []

    def record(field, old, new):
        events.append(TicketEvent(ticket=ticket, actor=actor, field=field,
                                  old_value=old, new_value=new))

    if "assignee" in changes and changes["assignee"] != ticket.assignee:
        new = changes["assignee"]
        if new is not None and not (new.is_active and new.is_technician):
            raise TicketError("Tickets can only be assigned to active technicians or admins.")
        record("assignee", _name(ticket.assignee), _name(new))
        ticket.assignee = new
        # Someone picked it up, so it's no longer "new".
        if new is not None and ticket.status == Status.NEW and "status" not in changes:
            changes["status"] = Status.OPEN

    if "priority" in changes and changes["priority"] != ticket.priority:
        record("priority", _label(Ticket.Priority, ticket.priority),
               _label(Ticket.Priority, changes["priority"]))
        ticket.priority = changes["priority"]
        ticket.sla_due_at = sla.compute_due(
            ticket.created_at, ticket.priority, ticket.sla_paused_seconds
        )

    for field, choices in (("category", Ticket.Category), ("title", None)):
        if field in changes and changes[field] != getattr(ticket, field):
            old, new = getattr(ticket, field), changes[field]
            record(field, _label(choices, old) if choices else old,
                   _label(choices, new) if choices else new)
            setattr(ticket, field, new)

    if "device" in changes and changes["device"] != ticket.device:
        record("device", getattr(ticket.device, "hostname", ""),
               getattr(changes["device"], "hostname", ""))
        ticket.device = changes["device"]
        ticket.device_snapshot = freeze_device(ticket.device)

    if "status" in changes and changes["status"] != ticket.status:
        old = ticket.status
        _change_status(ticket, changes["status"], now)
        record("status", _label(Status, old), _label(Status, ticket.status))

    ticket.save()
    TicketEvent.objects.bulk_create(events)
    return ticket


def _change_status(ticket: Ticket, new: str, now) -> None:
    old = ticket.status
    if new not in TRANSITIONS[old]:
        raise TicketError(
            f"A ticket can't go from '{_label(Status, old)}' to '{_label(Status, new)}'."
        )
    if old == Status.ON_HOLD:
        # Resume the SLA clock: push the due time later by the time spent on hold.
        ticket.sla_paused_seconds += int((now - ticket.sla_paused_at).total_seconds())
        ticket.sla_paused_at = None
        ticket.sla_due_at = sla.compute_due(
            ticket.created_at, ticket.priority, ticket.sla_paused_seconds
        )
    if new == Status.ON_HOLD:
        ticket.sla_paused_at = now
    if new == Status.RESOLVED:
        ticket.resolved_at = now
    if old == Status.RESOLVED and new == Status.OPEN:
        ticket.resolved_at = None  # reopened: the SLA clock runs again
    if new == Status.CLOSED:
        ticket.closed_at = now
    ticket.status = new


@transaction.atomic
def add_comment(ticket: Ticket, *, author, body: str, internal: bool = False) -> TicketComment:
    if ticket.status == Status.CLOSED:
        raise TicketError("Closed tickets can't get new comments.")
    comment = TicketComment.objects.create(
        ticket=ticket, author=author, body=body, is_internal=internal
    )
    # The user answered the question we were waiting on: take it off hold.
    # (author must be a real person: system comments on automatic tickets have no
    # author, and automatic tickets have no requester, but that's not a "reply".)
    is_requester_reply = author is not None and author == ticket.requester
    if ticket.status == Status.ON_HOLD and is_requester_reply and not internal:
        update_ticket(ticket, actor=author, status=Status.OPEN)
    return comment
