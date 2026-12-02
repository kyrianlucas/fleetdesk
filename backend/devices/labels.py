"""
QR code labels to stick on each computer.

A QR code is just text drawn as black and white squares. Ours contains the
device's web address, e.g. https://fleetdesk.school.org/devices/<uuid>.
Scan it with any phone camera and the device's page opens:
  - a technician sees the device's health, tickets and asset details
  - a teacher can report a problem with that exact device in two taps

The label sheet is a plain HTML page sized for A4 label sheets (3 x 7 labels
of 63.5 x 38.1 mm, a very common size), so it prints from any browser.
"""
import io

import segno
from django.template.loader import render_to_string
from django.utils import timezone

# Always draw the light squares in white. segno leaves them transparent by
# default, which turns a QR code unreadable on a dark background.
COLORS = {"dark": "#000", "light": "#fff"}


def make_qr(device):
    # error="m": the code still scans with ~15% of it scratched or dirty.
    return segno.make(device.page_url, error="m")


def qr_svg(device) -> str:
    """A standalone SVG image file. It MUST declare the SVG namespace (xmlns):
    browsers forgive a missing one inside an HTML page, but not in an image file."""
    buffer = io.BytesIO()
    make_qr(device).save(
        buffer, kind="svg", scale=4, border=2, xmldecl=False, svgns=True, **COLORS
    )
    return buffer.getvalue().decode()


def render_label_sheet(devices) -> str:
    labels = [
        {"device": device,
         "qr_data_uri": make_qr(device).svg_data_uri(scale=3, border=1, **COLORS)}
        for device in devices
    ]
    return render_to_string(
        "devices/labels.html", {"labels": labels, "printed_at": timezone.now()}
    )
