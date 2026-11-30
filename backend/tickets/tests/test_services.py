"""Ticket rules: status flow, assignment, history, device health snapshot."""
import pytest

from tickets import services
from tickets.models import Ticket

S = Ticket.Status


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        ([S.OPEN, S.ON_HOLD, S.OPEN, S.RESOLVED, S.CLOSED], True),
        ([S.RESOLVED, S.OPEN], True),  # reopen
        ([S.RESOLVED, S.ON_HOLD], False),  # must reopen first
        ([S.OPEN, S.NEW], False),  # can't become "new" again
    ],
)
def test_status_flow(make_ticket, tech, path, allowed):
    ticket = make_ticket()
    if allowed:
        for status in path:
            services.update_ticket(ticket, actor=tech, status=status)
        assert ticket.status == path[-1]
    else:
        *ok_steps, bad_step = path
        for status in ok_steps:
            services.update_ticket(ticket, actor=tech, status=status)
        with pytest.raises(services.TicketError, match="can't go from"):
            services.update_ticket(ticket, actor=tech, status=bad_step)


@pytest.mark.django_db
def test_closed_tickets_are_read_only(make_ticket, tech):
    ticket = make_ticket()
    services.update_ticket(ticket, actor=tech, status=S.CLOSED)

    with pytest.raises(services.TicketError, match="Closed"):
        services.update_ticket(ticket, actor=tech, priority=Ticket.Priority.P1)
    with pytest.raises(services.TicketError, match="Closed"):
        services.add_comment(ticket, author=tech, body="hello?")


@pytest.mark.django_db
def test_assigning_moves_new_ticket_to_open_and_records_history(make_ticket, tech, teacher):
    ticket = make_ticket(requester=teacher)
    services.update_ticket(ticket, actor=tech, assignee=tech)

    assert ticket.status == S.OPEN
    history = list(ticket.events.values_list("field", "old_value", "new_value"))
    assert history == [
        ("created", "", "Projector not working"),
        ("assignee", "", "tech.sam"),
        ("status", "New", "Open"),
    ]


@pytest.mark.django_db
def test_cannot_assign_to_end_users_or_deactivated_staff(make_ticket, tech, teacher, make_user):
    ticket = make_ticket()
    leaver = make_user("technician", is_active=False)

    for bad in (teacher, leaver):
        with pytest.raises(services.TicketError, match="active technicians"):
            services.update_ticket(ticket, actor=tech, assignee=bad)


@pytest.mark.django_db
def test_device_health_is_frozen_at_creation(make_ticket, teacher, device_with_health):
    ticket = make_ticket(requester=teacher, device=device_with_health)

    # Later the device gets cleaned up and reports a healthy disk...
    snapshot = device_with_health.latest_snapshot
    snapshot.pk = None
    snapshot.disk_percent = 40
    snapshot.save()
    device_with_health.record_checkin(snapshot)

    # ...but the ticket still shows what it looked like when the user reported it.
    ticket.refresh_from_db()
    frozen = ticket.device_snapshot
    assert frozen["hostname"] == "ROOM12-PC"
    assert frozen["status"] == "red"
    assert frozen["metrics"]["disk_percent"] == 94
    assert frozen["status_reasons"][0]["code"] == "disk_critical"


@pytest.mark.django_db
def test_user_reply_takes_ticket_off_hold(make_ticket, tech, teacher):
    ticket = make_ticket(requester=teacher)
    services.update_ticket(ticket, actor=tech, status=S.ON_HOLD)

    services.add_comment(ticket, author=teacher, body="I've brought the laptop to room 4")

    ticket.refresh_from_db()
    assert ticket.status == S.OPEN
    assert ticket.sla_paused_at is None


@pytest.mark.django_db
def test_staff_internal_note_does_not_take_ticket_off_hold(make_ticket, tech, teacher):
    ticket = make_ticket(requester=teacher)
    services.update_ticket(ticket, actor=tech, status=S.ON_HOLD)

    services.add_comment(ticket, author=tech, body="Waiting on parts", internal=True)

    ticket.refresh_from_db()
    assert ticket.status == S.ON_HOLD
