"""QR codes and the printable label sheet."""
import pytest
import segno
from django.contrib.admin.sites import site
from django.test import RequestFactory
from django.urls import reverse

from devices.labels import make_qr
from devices.models import Device


def make_device(hostname, **fields):
    device, _ = Device.create_with_key(hostname=hostname, platform="windows", **fields)
    return device


@pytest.mark.django_db
def test_qr_code_contains_the_device_page_url(settings):
    settings.FRONTEND_URL = "https://fleetdesk.school.example/"
    device = make_device("LIB-PC-07")

    expected = f"https://fleetdesk.school.example/devices/{device.pk}"
    assert device.page_url == expected  # trailing slash in the setting is handled

    # QR encoding is deterministic: the same text always gives the same squares.
    # So if our code's squares equal the squares for `expected`, a phone reads `expected`.
    assert make_qr(device).matrix == segno.make(expected, error="m").matrix


@pytest.mark.django_db
def test_qr_endpoint_returns_an_svg_image(client_for, make_user):
    device = make_device("LIB-PC-07")
    response = client_for(make_user("technician")).get(reverse("device-qr", args=[device.pk]))

    assert response.status_code == 200
    assert response["Content-Type"] == "image/svg+xml"
    svg = response.content.decode().lstrip()
    assert svg.startswith("<svg")
    # Without the namespace, browsers refuse to show it as an <img> (found in a browser test).
    assert 'xmlns="http://www.w3.org/2000/svg"' in svg
    # A white background, so it stays scannable on dark pages (also found in a browser test).
    assert "#fff" in svg


@pytest.mark.django_db
def test_label_sheet_for_selected_devices(client_for, make_user):
    a = make_device("LIB-PC-01", asset_tag="SD-001", serial_number="SN-1", location="Library")
    b = make_device("LIB-PC-02")
    make_device("NOT-SELECTED")

    response = client_for(make_user("technician")).get(
        reverse("device-labels"), {"ids": f"{a.pk},{b.pk}"}
    )

    html = response.content.decode()
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")
    assert "LIB-PC-01" in html and "LIB-PC-02" in html
    assert "NOT-SELECTED" not in html
    assert "Tag: SD-001" in html and "S/N: SN-1" in html
    assert html.count("data:image/svg+xml") == 2
    assert "2 labels" in html
    assert "color-scheme: light" in html  # paper stays white in dark mode


@pytest.mark.django_db
def test_label_sheet_by_location_skips_revoked_devices(client_for, make_user):
    make_device("LIB-PC-01", location="Library")
    make_device("LIB-OLD", location="Library", is_active=False)

    html = client_for(make_user("technician")).get(
        reverse("device-labels"), {"location": "library"}
    ).content.decode()

    assert "LIB-PC-01" in html
    assert "LIB-OLD" not in html


@pytest.mark.django_db
def test_label_sheet_rejects_bad_ids(client_for, make_user):
    response = client_for(make_user("technician")).get(
        reverse("device-labels"), {"ids": "not-a-uuid"}
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_end_users_cannot_print_labels(client_for, make_user):
    response = client_for(make_user("end_user")).get(reverse("device-labels"))
    assert response.status_code == 403


@pytest.mark.django_db
def test_admin_print_action(make_user):
    make_device("LIB-PC-01")
    admin_user = make_user("admin", is_staff=True, is_superuser=True)
    request = RequestFactory().post("/admin/devices/device/")
    request.user = admin_user

    model_admin = site._registry[Device]
    response = model_admin.print_qr_labels(request, Device.objects.all())

    assert "LIB-PC-01" in response.content.decode()
