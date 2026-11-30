"""The SLA timer: due times, pausing on hold, and the on_track/at_risk/breached states."""
from datetime import timedelta

import pytest

from tickets import services
from tickets.models import Ticket

P1, P3, P4 = Ticket.Priority.P1, Ticket.Priority.P3, Ticket.Priority.P4
S = Ticket.Status


def state(ticket):
    ticket.refresh_from_db()
    return ticket.sla_status()["state"]


@pytest.mark.django_db
@pytest.mark.parametrize(("priority", "hours"), [(P1, 4), (P3, 24), (P4, 72)])
def test_due_time_depends_on_priority(clock, make_ticket, priority, hours):
    ticket = make_ticket(priority=priority)
    assert ticket.sla_due_at == clock.now + timedelta(hours=hours)


@pytest.mark.django_db
def test_states_as_time_passes(clock, make_ticket):
    ticket = make_ticket(priority=P1)  # 4 hours; "at risk" in the last hour
    assert state(ticket) == "on_track"

    clock.advance(hours=3, minutes=30)
    assert state(ticket) == "at_risk"
    assert ticket.sla_status()["seconds_remaining"] == 30 * 60

    clock.advance(hours=1)
    assert state(ticket) == "breached"
    assert ticket.sla_status()["seconds_remaining"] == -30 * 60


@pytest.mark.django_db
def test_resolved_in_time_is_met_forever(clock, make_ticket, tech):
    ticket = make_ticket(priority=P1)
    clock.advance(hours=2)
    services.update_ticket(ticket, actor=tech, status=S.RESOLVED)

    clock.advance(days=30)  # long after the due time...
    assert state(ticket) == "met"  # ...it still counts as met


@pytest.mark.django_db
def test_resolved_late_is_breached(clock, make_ticket, tech):
    ticket = make_ticket(priority=P1)
    clock.advance(hours=5)
    services.update_ticket(ticket, actor=tech, status=S.RESOLVED)
    assert state(ticket) == "breached"


@pytest.mark.django_db
def test_on_hold_pauses_the_clock_and_moves_the_due_time(clock, make_ticket, tech):
    ticket = make_ticket(priority=P1)
    original_due = ticket.sla_due_at

    clock.advance(hours=1)
    services.update_ticket(ticket, actor=tech, status=S.ON_HOLD)  # "bring the laptop in"
    clock.advance(hours=10)  # user takes 10 hours: not IT's fault
    assert state(ticket) == "paused"
    assert ticket.sla_status()["seconds_remaining"] == 3 * 3600  # frozen at 3h left

    services.update_ticket(ticket, actor=tech, status=S.OPEN)
    ticket.refresh_from_db()
    assert ticket.sla_due_at == original_due + timedelta(hours=10)
    assert ticket.sla_paused_seconds == 10 * 3600
    assert state(ticket) == "on_track"


@pytest.mark.django_db
def test_raising_priority_recalculates_from_creation_time(clock, make_ticket, tech):
    ticket = make_ticket(priority=P3)  # created 09:00, due tomorrow 09:00
    created = ticket.created_at
    clock.advance(hours=1)

    services.update_ticket(ticket, actor=tech, priority=P1)

    ticket.refresh_from_db()
    assert ticket.sla_due_at == created + timedelta(hours=4)  # 13:00, not 14:00


@pytest.mark.django_db
def test_reopening_restarts_the_clock_check(clock, make_ticket, tech):
    ticket = make_ticket(priority=P1)
    services.update_ticket(ticket, actor=tech, status=S.RESOLVED)
    assert state(ticket) == "met"

    clock.advance(hours=6)
    services.update_ticket(ticket, actor=tech, status=S.OPEN)  # "it broke again"

    ticket.refresh_from_db()
    assert ticket.resolved_at is None
    assert state(ticket) == "breached"
