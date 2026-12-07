"""/api/tickets/ - who can see and do what."""
from datetime import timedelta

import pytest
from django.urls import reverse

from tickets import services
from tickets.models import Ticket

LIST = reverse("ticket-list")


def detail(ticket):
    return reverse("ticket-detail", args=[ticket.pk])


def comments(ticket):
    return reverse("ticket-comments", args=[ticket.pk])


# --- Creating -------------------------------------------------------------

@pytest.mark.django_db
def test_anonymous_cannot_use_tickets(api_client):
    assert api_client.get(LIST).status_code == 401


@pytest.mark.django_db
def test_end_user_submits_ticket(client_for, teacher):
    response = client_for(teacher).post(
        LIST,
        {"title": "Can't print", "description": "Printer in room 12", "category": "hardware",
         "priority": "p1"},  # end users can't choose P1...
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["reference"].startswith("FD-")
    assert body["status"] == "new"
    assert body["priority"] == "p3"  # ...IT sets priority when triaging
    assert body["requester"]["username"] == "ms.jones"
    assert body["sla"]["state"] == "on_track"
    assert body["sla"]["target_hours"] == 24


@pytest.mark.django_db
def test_ticket_with_device_includes_health_snapshot(client_for, teacher, device_with_health):
    response = client_for(teacher).post(
        LIST, {"title": "PC very slow", "device": str(device_with_health.pk)}, format="json"
    )

    body = response.json()
    assert body["device_hostname"] == "ROOM12-PC"
    assert body["device_snapshot"]["metrics"]["disk_percent"] == 94


@pytest.mark.django_db
def test_technician_logs_phone_call_for_a_teacher(client_for, tech, teacher):
    response = client_for(tech).post(
        LIST,
        {"title": "Whole lab offline", "requester": teacher.pk, "priority": "p1"},
        format="json",
    )

    body = response.json()
    assert body["requester"]["username"] == "ms.jones"
    assert body["priority"] == "p1"
    assert body["events"][0]["actor"] == "tech.sam"  # history shows who really filed it


# --- Seeing ---------------------------------------------------------------

@pytest.mark.django_db
def test_end_users_only_see_their_own_tickets(client_for, make_ticket, teacher, other_teacher):
    mine = make_ticket(requester=teacher, title="Mine")
    theirs = make_ticket(requester=other_teacher, title="Theirs")
    client = client_for(teacher)

    titles = [t["title"] for t in client.get(LIST).json()["results"]]
    assert titles == ["Mine"]
    assert client.get(detail(mine)).status_code == 200
    assert client.get(detail(theirs)).status_code == 404  # not even "forbidden"


@pytest.mark.django_db
def test_technicians_see_every_ticket(client_for, make_ticket, tech, teacher, other_teacher):
    make_ticket(requester=teacher)
    make_ticket(requester=other_teacher)
    assert len(client_for(tech).get(LIST).json()["results"]) == 2


@pytest.mark.django_db
def test_filters(client_for, make_ticket, tech, teacher, clock):
    mine = make_ticket(requester=teacher, title="assigned to me")
    services.update_ticket(mine, actor=tech, assignee=tech)
    old_p1 = make_ticket(requester=teacher, title="old P1", priority="p1")
    done = make_ticket(requester=teacher, title="done")
    services.update_ticket(done, actor=tech, status="resolved")
    clock.advance(hours=5)  # the P1 (4h target) is now breached
    client = client_for(tech)

    def titles(**params):
        return sorted(t["title"] for t in client.get(LIST, params).json()["results"])

    assert titles(assignee="me") == ["assigned to me"]
    assert titles(assignee="none") == ["done", "old P1"]
    assert titles(open="true") == ["assigned to me", "old P1"]
    assert titles(status="resolved") == ["done"]
    assert titles(sla="breached") == ["old P1"]
    assert old_p1.sla_due_at < clock.now - timedelta(minutes=59)


@pytest.mark.django_db
def test_search_by_text_or_ticket_number(client_for, make_ticket, tech, teacher):
    printer = make_ticket(requester=teacher, title="Printer jammed in room 4")
    make_ticket(requester=teacher, title="Wi-Fi slow", description="the printer room too")
    make_ticket(requester=teacher, title="Projector")
    client = client_for(tech)

    def titles(search):
        return sorted(t["title"] for t in client.get(LIST, {"search": search}).json()["results"])

    assert titles("printer") == ["Printer jammed in room 4", "Wi-Fi slow"]  # title + description
    assert titles(printer.reference) == ["Printer jammed in room 4"]  # "FD-0000x"
    assert titles(str(printer.pk)) == ["Printer jammed in room 4"]


@pytest.mark.django_db
def test_filter_by_device(client_for, make_ticket, tech, teacher, device_with_health):
    make_ticket(requester=teacher, title="About ROOM12", device=device_with_health)
    make_ticket(requester=teacher, title="Something else")
    client = client_for(tech)

    rows = client.get(LIST, {"device": str(device_with_health.pk)}).json()["results"]
    assert [t["title"] for t in rows] == ["About ROOM12"]
    assert client.get(LIST, {"device": "not-a-uuid"}).json()["results"] == []


@pytest.mark.django_db
def test_search_never_shows_other_peoples_tickets(client_for, make_ticket, teacher, other_teacher):
    theirs = make_ticket(requester=other_teacher, title="Secret printer issue")
    results = client_for(teacher).get(LIST, {"search": str(theirs.pk)}).json()["results"]
    assert results == []


@pytest.mark.django_db
def test_detail_lists_the_allowed_next_statuses(client_for, make_ticket, tech):
    ticket = make_ticket()
    client = client_for(tech)
    assert client.get(detail(ticket)).json()["allowed_statuses"] == [
        "open", "on_hold", "resolved", "closed",
    ]
    services.update_ticket(ticket, actor=tech, status="resolved")
    assert client.get(detail(ticket)).json()["allowed_statuses"] == ["open", "closed"]
    services.update_ticket(ticket, actor=tech, status="closed")
    assert client.get(detail(ticket)).json()["allowed_statuses"] == []


# --- Changing -------------------------------------------------------------

@pytest.mark.django_db
def test_end_users_cannot_change_tickets(client_for, make_ticket, teacher):
    ticket = make_ticket(requester=teacher)
    response = client_for(teacher).patch(detail(ticket), {"status": "closed"}, format="json")
    assert response.status_code == 403


@pytest.mark.django_db
def test_technician_assigns_and_prioritises(client_for, make_ticket, tech, teacher):
    ticket = make_ticket(requester=teacher)
    response = client_for(tech).patch(
        detail(ticket), {"assignee": tech.pk, "priority": "p2"}, format="json"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["assignee"]["username"] == "tech.sam"
    assert body["status"] == "open"
    assert body["sla"]["target_hours"] == 8


@pytest.mark.django_db
def test_rule_violations_return_400_with_a_clear_message(client_for, make_ticket, tech, teacher):
    ticket = make_ticket(requester=teacher)
    client = client_for(tech)

    response = client.patch(detail(ticket), {"assignee": teacher.pk}, format="json")
    assert response.status_code == 400
    assert "technicians" in response.json()["detail"]

    client.patch(detail(ticket), {"status": "closed"}, format="json")
    response = client.patch(detail(ticket), {"status": "open"}, format="json")
    assert response.status_code == 400
    assert "Closed" in response.json()["detail"]


@pytest.mark.django_db
def test_tickets_cannot_be_deleted_or_replaced(client_for, make_ticket, tech):
    ticket = make_ticket()
    client = client_for(tech)
    assert client.delete(detail(ticket)).status_code == 405
    assert client.put(detail(ticket), {"title": "x"}, format="json").status_code == 405


# --- Comments -------------------------------------------------------------

@pytest.mark.django_db
def test_internal_notes_are_hidden_from_end_users(client_for, make_ticket, tech, teacher):
    ticket = make_ticket(requester=teacher)
    client_for(tech).post(comments(ticket), {"body": "On my way"}, format="json")
    client_for(tech).post(
        comments(ticket), {"body": "3rd time this month", "is_internal": True}, format="json"
    )

    teacher_client = client_for(teacher)
    seen_in_list = [c["body"] for c in teacher_client.get(comments(ticket)).json()]
    seen_in_detail = [c["body"] for c in teacher_client.get(detail(ticket)).json()["comments"]]
    staff_sees = [c["body"] for c in client_for(tech).get(comments(ticket)).json()]

    assert seen_in_list == seen_in_detail == ["On my way"]
    assert staff_sees == ["On my way", "3rd time this month"]


@pytest.mark.django_db
def test_end_users_cannot_write_internal_notes(client_for, make_ticket, teacher):
    ticket = make_ticket(requester=teacher)
    response = client_for(teacher).post(
        comments(ticket), {"body": "secret?", "is_internal": True}, format="json"
    )
    assert response.status_code == 201
    assert response.json()["is_internal"] is False


@pytest.mark.django_db
def test_end_users_cannot_comment_on_other_peoples_tickets(
    client_for, make_ticket, teacher, other_teacher
):
    theirs = make_ticket(requester=other_teacher)
    response = client_for(teacher).post(comments(theirs), {"body": "hi"}, format="json")
    assert response.status_code == 404


@pytest.mark.django_db
def test_automatic_tickets_can_exist_without_a_requester(make_ticket):
    ticket = make_ticket(requester=None, source=Ticket.Source.AUTOMATIC)
    assert ticket.requester is None
    assert ticket.reference == f"FD-{ticket.pk:05d}"
