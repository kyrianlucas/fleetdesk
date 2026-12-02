"""Management commands: create_enrollment_token and demo_assets."""
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse

from accounts.models import User
from devices.models import Device, EnrollmentToken


def run(*args):
    out = StringIO()
    call_command(*args, stdout=out)
    return out.getvalue()


@pytest.mark.django_db
def test_create_enrollment_token_prints_a_working_token(api_client):
    raw = run("create_enrollment_token", "--name", "Demo", "--max-uses", "2", "--quiet").strip()

    token = EnrollmentToken.objects.get()
    assert raw.startswith("fde_")
    assert token.max_uses == 2
    response = api_client.post(
        reverse("agent_enroll"),
        {"enrollment_token": raw, "hostname": "X", "platform": "linux"},
        format="json",
    )
    assert response.status_code == 201


@pytest.mark.django_db
def test_create_enrollment_token_checks_its_input():
    with pytest.raises(CommandError):
        run("create_enrollment_token", "--days", "365")
    with pytest.raises(CommandError):
        run("create_enrollment_token", "--max-uses", "0")


def demo_device(hostname, **fields):
    device, _ = Device.create_with_key(hostname=hostname, platform="windows", **fields)
    return device


@pytest.mark.django_db
def test_demo_assets_fills_in_inventory_details():
    lib = demo_device("LIB-PC-01")
    laptop = demo_device("TCH-LAPTOP-01")
    mine = demo_device("MY-REAL-PC")  # not a demo hostname

    output = run("demo_assets")

    lib.refresh_from_db()
    laptop.refresh_from_db()
    mine.refresh_from_db()
    assert lib.location == "Library"
    assert lib.asset_tag.startswith("SD-")
    assert lib.warranty_expires > lib.purchase_date
    assert laptop.location == "Staff room"
    assert laptop.assigned_to.get_full_name() == "Dana Jones"
    assert mine.location == ""  # real devices are left alone
    assert "2 demo device" in output


@pytest.mark.django_db
def test_demo_teachers_cannot_log_in():
    demo_device("TCH-LAPTOP-01")
    run("demo_assets")
    assert not User.objects.get(username="dana.jones").has_usable_password()


@pytest.mark.django_db
def test_demo_assets_keeps_details_someone_already_entered():
    lib = demo_device("LIB-PC-01", location="Room 99 (moved)")
    run("demo_assets")
    lib.refresh_from_db()
    assert lib.location == "Room 99 (moved)"

    run("demo_assets", "--force")
    lib.refresh_from_db()
    assert lib.location == "Library"
