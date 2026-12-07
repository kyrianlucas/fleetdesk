"""Asset management: editing inventory details, filters, 'my devices', and QR scans."""
from datetime import date, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from devices.models import Device

ENROLL = reverse("agent_enroll")


def detail(device):
    return reverse("device-detail", args=[device.pk])


def make_device(hostname, **fields):
    device, _ = Device.create_with_key(hostname=hostname, platform="windows", **fields)
    return device


# --- Hardware info from the agent ------------------------------------------

@pytest.mark.django_db
def test_enrollment_stores_hardware_info(api_client, enrollment):
    _, raw = enrollment
    response = api_client.post(ENROLL, {
        "enrollment_token": raw, "hostname": "LIB-PC-01", "platform": "windows",
        "manufacturer": "HP", "hardware_model": "EliteBook 840 G10", "serial_number": "5CG1234XYZ",
    }, format="json")

    device = Device.objects.get(pk=response.json()["device_id"])
    assert (device.manufacturer, device.hardware_model, device.serial_number) == (
        "HP", "EliteBook 840 G10", "5CG1234XYZ"
    )


@pytest.mark.django_db
def test_old_agents_without_hardware_info_still_enroll(api_client, enrollment):
    _, raw = enrollment
    response = api_client.post(
        ENROLL, {"enrollment_token": raw, "hostname": "OLD", "platform": "linux"}, format="json"
    )
    assert response.status_code == 201


@pytest.mark.django_db
def test_reenrolled_computer_is_flagged_not_crashed(api_client, enrollment):
    """Reinstalling the agent sends the same serial again. Don't fail, flag it."""
    _, raw = enrollment
    original = make_device("LIB-PC-01", serial_number="5CG1234XYZ")

    response = api_client.post(ENROLL, {
        "enrollment_token": raw, "hostname": "LIB-PC-01", "platform": "windows",
        "serial_number": "5CG1234XYZ",
    }, format="json")

    assert response.status_code == 201
    new = Device.objects.get(pk=response.json()["device_id"])
    assert new.serial_number == ""
    assert "Possibly re-enrolled" in new.notes
    assert str(original.pk) in new.notes


# --- Editing asset details -------------------------------------------------

@pytest.mark.django_db
def test_technician_records_asset_details(client_for, make_user):
    device = make_device("LIB-PC-01")
    teacher = make_user("end_user", username="ms.jones")

    response = client_for(make_user("technician")).patch(detail(device), {
        "asset_tag": "SD-00123", "location": "Library", "assigned_to": teacher.pk,
        "purchase_date": "2024-08-15", "warranty_expires": "2027-08-15",
    }, format="json")

    assert response.status_code == 200
    body = response.json()
    assert body["asset_tag"] == "SD-00123"
    assert body["assigned_to"]["username"] == "ms.jones"
    assert body["page_url"] == f"http://localhost:5173/devices/{device.pk}"
    assert "status" in body  # full device returned, not just the edited fields


@pytest.mark.django_db
def test_end_users_cannot_edit_assets(client_for, make_user):
    device = make_device("LIB-PC-01")
    response = client_for(make_user("end_user")).patch(
        detail(device), {"location": "My house"}, format="json"
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_health_fields_cannot_be_edited_through_asset_api(client_for, make_user):
    device = make_device("LIB-PC-01")
    client_for(make_user("technician")).patch(
        detail(device), {"status": "green", "hostname": "HACKED", "location": "Lab"},
        format="json",
    )
    device.refresh_from_db()
    assert device.hostname == "LIB-PC-01"  # ignored: not an asset field
    assert device.status == "red"
    assert device.location == "Lab"


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["serial_number", "asset_tag"])
def test_serial_and_asset_tag_must_be_unique(client_for, make_user, field):
    make_device("A", **{field: "DUP-1"})
    other = make_device("B")

    response = client_for(make_user("technician")).patch(
        detail(other), {field: "DUP-1"}, format="json"
    )

    assert response.status_code == 400
    assert "Already used by A" in response.json()[field][0]


@pytest.mark.django_db
def test_many_devices_can_have_no_serial_yet():
    make_device("A")
    make_device("B")  # both serial "": allowed
    assert Device.objects.filter(serial_number="").count() == 2


@pytest.mark.django_db
def test_cannot_assign_to_deactivated_user(client_for, make_user):
    device = make_device("A")
    leaver = make_user("end_user", is_active=False)
    response = client_for(make_user("technician")).patch(
        detail(device), {"assigned_to": leaver.pk}, format="json"
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_warranty_cannot_end_before_purchase(client_for, make_user):
    device = make_device("A")
    response = client_for(make_user("technician")).patch(
        detail(device), {"purchase_date": "2025-01-01", "warranty_expires": "2024-01-01"},
        format="json",
    )
    assert response.status_code == 400


# --- Filters ----------------------------------------------------------------

@pytest.mark.django_db
def test_asset_filters(client_for, make_user):
    tech = make_user("technician")
    today = timezone.localdate()
    make_device("LIB-PC-01", location="Library", serial_number="SN-AAA", assigned_to=tech,
                warranty_expires=today + timedelta(days=30))
    make_device("LIB-PC-02", location="library", asset_tag="SD-777")
    make_device("GYM-PC-01", location="Gym", warranty_expires=today + timedelta(days=400))
    client = client_for(tech)

    def hostnames(**params):
        return [d["hostname"] for d in client.get(reverse("device-list"), params).json()["results"]]

    assert hostnames(location="LIBRARY") == ["LIB-PC-01", "LIB-PC-02"]  # case-insensitive
    assert hostnames(assigned_to="me") == ["LIB-PC-01"]
    assert hostnames(assigned_to="none") == ["GYM-PC-01", "LIB-PC-02"]
    assert hostnames(search="sd-77") == ["LIB-PC-02"]  # asset tag
    assert hostnames(search="SN-AAA") == ["LIB-PC-01"]  # serial number
    assert hostnames(warranty="expiring") == ["LIB-PC-01"]


# --- What any logged-in user can see ---------------------------------------

@pytest.mark.django_db
def test_my_devices(client_for, make_user):
    teacher = make_user("end_user")
    make_device("MINE", assigned_to=teacher, location="Room 12")
    make_device("NOT-MINE")

    rows = client_for(teacher).get(reverse("device-mine")).json()

    assert rows == [{"id": rows[0]["id"], "hostname": "MINE", "asset_tag": "",
                     "location": "Room 12", "platform": "windows"}]


@pytest.mark.django_db
def test_scanning_a_label_as_a_teacher_shows_only_basic_info(client_for, make_user):
    device = make_device("LIB-PC-07", location="Library", serial_number="SECRET-SN")
    response = client_for(make_user("end_user")).get(reverse("device-scan", args=[device.pk]))

    assert response.status_code == 200
    assert response.json()["hostname"] == "LIB-PC-07"
    assert "SECRET-SN" not in response.content.decode()
    assert "status" not in response.json()


@pytest.mark.django_db
def test_scanning_a_label_as_a_technician_shows_everything(client_for, make_user):
    device = make_device("LIB-PC-07", serial_number="SN-1")
    body = client_for(make_user("technician")).get(reverse("device-scan", args=[device.pk])).json()
    assert body["serial_number"] == "SN-1"
    assert "status" in body


@pytest.mark.django_db
def test_scanning_needs_login_and_an_active_device(api_client, client_for, make_user):
    device = make_device("OLD", is_active=False)
    assert api_client.get(reverse("device-scan", args=[device.pk])).status_code == 401
    response = client_for(make_user("end_user")).get(reverse("device-scan", args=[device.pk]))
    assert response.status_code == 404


@pytest.mark.django_db
def test_purchase_date_round_trip(client_for, make_user):
    device = make_device("A")
    client_for(make_user("technician")).patch(
        detail(device), {"purchase_date": "2024-08-15"}, format="json"
    )
    device.refresh_from_db()
    assert device.purchase_date == date(2024, 8, 15)
