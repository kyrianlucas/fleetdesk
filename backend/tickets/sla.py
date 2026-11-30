"""
The SLA timer.

An SLA (Service Level Agreement) is IT's promise: "a P1 ticket is fixed within
4 hours". Each ticket gets a due time when it's created:

    due = created_at + target hours for its priority + time spent "on hold"

"On hold" means we're waiting for the user (e.g. "please bring the laptop in").
That time doesn't count against IT, so the clock pauses and the due time moves
later by however long it was paused.

The SLA states:
    on_track   plenty of time left
    at_risk    less than 25% of the time left: needs attention now
    breached   past the due time and still not resolved
    paused     ticket is on hold
    met        resolved in time  /  "breached" if it was resolved late
"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

AT_RISK_FRACTION = 0.25


def target_hours(priority: str) -> float:
    return settings.TICKET_SLA_HOURS[priority]


def compute_due(created_at, priority: str, paused_seconds: int = 0):
    return created_at + timedelta(hours=target_hours(priority), seconds=paused_seconds)


def describe(ticket, now=None) -> dict:
    now = now or timezone.now()
    due = ticket.sla_due_at
    window = timedelta(hours=target_hours(ticket.priority))
    finished_at = ticket.resolved_at or ticket.closed_at

    if finished_at is not None:
        state = "met" if finished_at <= due else "breached"
        remaining = None
    elif ticket.sla_paused_at is not None:
        state = "paused"
        remaining = due - ticket.sla_paused_at  # frozen at the moment it was paused
    else:
        remaining = due - now
        if remaining.total_seconds() < 0:
            state = "breached"
        elif remaining < window * AT_RISK_FRACTION:
            state = "at_risk"
        else:
            state = "on_track"

    return {
        "due_at": due,
        "state": state,
        "target_hours": target_hours(ticket.priority),
        # Negative = how long ago it was breached.
        "seconds_remaining": int(remaining.total_seconds()) if remaining is not None else None,
    }
