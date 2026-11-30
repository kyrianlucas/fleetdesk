"""The green / yellow / red rules (pure function, no database needed)."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from devices.health import GREEN, RED, YELLOW, Thresholds, evaluate, human_duration

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
T = Thresholds()  # defaults: cpu 85, ram 90, disk 80/90, offline after 120s


def snap(cpu=10.0, ram=40.0, disk=50.0):
    return SimpleNamespace(cpu_percent=cpu, ram_percent=ram, disk_percent=disk)


def check(snapshot, seconds_ago=10, thresholds=T):
    last_seen = NOW - timedelta(seconds=seconds_ago)
    return evaluate(last_seen_at=last_seen, snapshot=snapshot, now=NOW, thresholds=thresholds)


def codes(reasons):
    return [r["code"] for r in reasons]


def test_healthy_device_is_green():
    assert check(snap()) == (GREEN, [])


@pytest.mark.parametrize(
    ("snapshot", "code"),
    [
        (snap(disk=80), "disk_high"),  # exactly AT the threshold counts
        (snap(disk=89.9), "disk_high"),
        (snap(cpu=85), "cpu_high"),
        (snap(ram=95), "ram_high"),
    ],
)
def test_warning_levels_are_yellow(snapshot, code):
    status, reasons = check(snapshot)
    assert status == YELLOW
    assert codes(reasons) == [code]


def test_just_below_thresholds_is_still_green():
    assert check(snap(cpu=84.9, ram=89.9, disk=79.9))[0] == GREEN


def test_disk_over_90_is_red():
    status, reasons = check(snap(disk=93.4))
    assert status == RED
    assert codes(reasons) == ["disk_critical"]
    assert reasons[0]["message"] == "Disk 93% full (red at 90%)"


def test_worst_problem_decides_the_colour_and_all_are_listed():
    status, reasons = check(snap(cpu=99, ram=97, disk=95))
    assert status == RED
    assert codes(reasons) == ["disk_critical", "cpu_high", "ram_high"]


def test_no_checkin_for_over_2_minutes_is_red_offline():
    status, reasons = check(snap(), seconds_ago=121)
    assert status == RED
    assert codes(reasons) == ["offline"]
    assert reasons[0]["message"] == "No check-in for over 2 minutes"


def test_offline_hides_stale_metric_warnings():
    """A full disk reported 3 hours ago isn't today's news: just say 'offline'."""
    _, reasons = check(snap(disk=99), seconds_ago=3 * 3600)
    assert codes(reasons) == ["offline"]


def test_exactly_at_offline_limit_is_still_online():
    assert check(snap(), seconds_ago=120)[0] == GREEN


def test_never_checked_in_is_red():
    status, reasons = evaluate(last_seen_at=None, snapshot=None, now=NOW, thresholds=T)
    assert status == RED
    assert codes(reasons) == ["never_seen"]


def test_thresholds_can_be_customised():
    strict = Thresholds(disk_warn=50, disk_critical=60)
    assert check(snap(disk=55), thresholds=strict)[0] == YELLOW
    assert check(snap(disk=65), thresholds=strict)[0] == RED


def test_thresholds_are_read_from_settings(settings):
    settings.HEALTH_THRESHOLDS = {**settings.HEALTH_THRESHOLDS, "cpu_warn": 50}
    status, _ = evaluate(
        last_seen_at=NOW, snapshot=snap(cpu=60), now=NOW
    )  # no thresholds passed: uses settings
    assert status == YELLOW


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(120, "2 minutes"), (60, "1 minute"), (90, "90 seconds"), (86400, "1 day"), (7200, "2 hours")],
)
def test_human_duration(seconds, text):
    assert human_duration(seconds) == text
