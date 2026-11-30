"""Does a device match a rule? True / False / None (can't tell)."""
from datetime import timedelta

import pytest

from alerts.engine import check_condition
from alerts.models import AlertRule
from devices.models import Device


@pytest.mark.django_db
def test_disk_over_threshold_matches(make_rule, device, report, now):
    report(device, disk=94)
    matches, detail = check_condition(make_rule(threshold=90), device, now)
    assert matches is True
    assert detail == "Disk usage is 94%"


@pytest.mark.django_db
def test_disk_under_threshold_does_not_match(make_rule, device, report, now):
    report(device, disk=85)
    assert check_condition(make_rule(threshold=90), device, now)[0] is False


@pytest.mark.django_db
def test_metric_rules_say_cant_tell_when_device_is_offline(make_rule, device, report, now):
    """A full disk reported 10 minutes ago doesn't tell us anything about NOW."""
    report(device, minutes_ago=10, disk=40)
    assert check_condition(make_rule(), device, now)[0] is None


@pytest.mark.django_db
@pytest.mark.parametrize(("hours_ago", "expected"), [(25, True), (23, False)])
def test_offline_rule(make_rule, device, report, now, hours_ago, expected):
    rule = make_rule(metric=AlertRule.Metric.OFFLINE, threshold=24)
    report(device, minutes_ago=hours_ago * 60)
    assert check_condition(rule, device, now)[0] is expected


@pytest.mark.django_db
def test_never_checked_in_counts_as_offline_since_enrollment(make_rule, device, now):
    Device.objects.filter(pk=device.pk).update(enrolled_at=now - timedelta(hours=30))
    device.refresh_from_db()
    rule = make_rule(metric=AlertRule.Metric.OFFLINE, threshold=24)
    assert check_condition(rule, device, now)[0] is True


# --- "Sustained" rules: CPU must stay high, not just spike -----------------

def cpu_rule(make_rule):
    return make_rule(metric=AlertRule.Metric.CPU, threshold=90, sustained_minutes=15)


@pytest.mark.django_db
def test_cpu_high_for_the_whole_window_matches(make_rule, device, report, now):
    for minute in range(20, -1, -1):  # one check-in per minute for 20 minutes
        report(device, minutes_ago=minute, cpu=95)
    matches, detail = check_condition(cpu_rule(make_rule), device, now)
    assert matches is True
    assert "for 15 minutes" in detail


@pytest.mark.django_db
def test_a_short_cpu_spike_does_not_match(make_rule, device, report, now):
    for minute in range(20, -1, -1):
        report(device, minutes_ago=minute, cpu=95 if minute < 3 else 30)
    assert check_condition(cpu_rule(make_rule), device, now)[0] is False


@pytest.mark.django_db
def test_one_dip_in_the_window_breaks_it(make_rule, device, report, now):
    for minute in range(20, -1, -1):
        report(device, minutes_ago=minute, cpu=50 if minute == 7 else 95)
    assert check_condition(cpu_rule(make_rule), device, now)[0] is False


@pytest.mark.django_db
def test_not_enough_history_yet_is_cant_tell(make_rule, device, report, now):
    for minute in range(5, -1, -1):  # device only started reporting 5 minutes ago
        report(device, minutes_ago=minute, cpu=99)
    assert check_condition(cpu_rule(make_rule), device, now)[0] is None


@pytest.mark.django_db
def test_condition_text(make_rule):
    assert make_rule(threshold=90).condition_text == "Disk usage >= 90%"
    assert cpu_rule(make_rule).condition_text == "CPU usage >= 90% for 15 minutes"
    offline = make_rule(metric=AlertRule.Metric.OFFLINE, threshold=24)
    assert offline.condition_text == "No check-in for 1 day"
