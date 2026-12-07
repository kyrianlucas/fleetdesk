"""The demo fleet and simulator, tested with a fake server and a fake clock."""
from collections import Counter

import pytest
from test_collector import SERVER_CHECKIN_FIELDS  # the server's field list, defined once

from fleetdesk_agent.client import DeviceKeyRejected, EnrollmentRejected, TemporaryError
from fleetdesk_agent.fleet import build_fleet
from fleetdesk_agent.simulator import Simulator, StateFile

SERVER = "http://test-server"


# --- The fleet ------------------------------------------------------------------

def test_fleet_has_50_unique_realistic_devices():
    fleet = build_fleet(50)

    assert len(fleet) == 50
    assert len({d.hostname for d in fleet}) == 50
    assert len({d.serial_number for d in fleet}) == 50
    assert Counter(d.platform for d in fleet) == {"windows": 44, "macos": 4, "linux": 2}
    assert "LIB-PC-01" in {d.hostname for d in fleet}


def test_same_seed_gives_the_same_fleet():
    first = [(d.hostname, d.serial_number, d.persona) for d in build_fleet(50, seed=1)]
    again = [(d.hostname, d.serial_number, d.persona) for d in build_fleet(50, seed=1)]
    other = [(d.hostname, d.serial_number, d.persona) for d in build_fleet(50, seed=2)]
    assert first == again
    assert first != other


def test_mostly_healthy_with_a_few_problem_devices():
    personas = Counter(d.persona for d in build_fleet(50))
    problems = sum(n for p, n in personas.items() if p not in ("normal", "busy"))
    assert 8 <= problems <= 12  # about one in five: enough to demo, not a disaster
    assert {"disk_full", "disk_filling", "ram_hog", "cpu_stuck", "flaky", "dead"} <= set(personas)


def test_count_can_be_smaller():
    assert len(build_fleet(5)) == 5


def test_reports_match_the_server_api_and_stay_in_range():
    for device in build_fleet(50):
        for t in range(0, 600, 30):
            report = device.snapshot(float(t))
            assert set(report) == (SERVER_CHECKIN_FIELDS - {"collected_at"}) | {"security"}
            for field in ("cpu_percent", "ram_percent", "disk_percent"):
                assert 0 <= report[field] <= 100


def by_persona(persona):
    return next(d for d in build_fleet(50) if d.persona == persona)


def test_problem_personas_show_their_problem():
    assert by_persona("disk_full").snapshot(0)["disk_percent"] >= 90
    assert by_persona("ram_hog").snapshot(0)["ram_percent"] >= 90
    assert by_persona("cpu_stuck").snapshot(0)["cpu_percent"] >= 90


def test_filling_disk_crosses_90_percent_within_minutes():
    device = by_persona("disk_filling")
    first = device.snapshot(0)["disk_percent"]
    for t in range(30, 30 * 30, 30):  # 15 minutes of check-ins
        last = device.snapshot(t)["disk_percent"]
    assert first < 90 <= last


def test_a_few_devices_have_security_problems():
    by_name = {d.hostname: d.security for d in build_fleet(50)}
    assert by_name["OFFICE-PC-02"]["antivirus_enabled"] is False
    assert by_name["TCH-LAPTOP-04"]["disk_encrypted"] is False
    assert by_name["LAB2-PC-02"]["days_since_update"] == 47
    assert by_name["LIB-PC-01"]["antivirus_enabled"] is True  # most are fine
    assert by_name["ART-MAC-01"]["antivirus_enabled"] is None  # can't check on macOS


def test_dead_device_stops_after_two_minutes():
    device = by_persona("dead")
    assert device.is_online(60)
    assert not device.is_online(180)
    assert device.is_offline_now(180)


def test_flaky_device_goes_offline_and_comes_back():
    device = by_persona("flaky")
    seen = [device.is_online(float(t)) for t in range(0, 4 * 3600, 30)]
    assert False in seen  # dropped off at some point...
    assert seen[-200:].count(True) > 0  # ...and kept coming back


# --- The simulator ---------------------------------------------------------------

class FakeServer:
    def __init__(self, enroll_errors=()):
        self.enroll_errors = list(enroll_errors)
        self.enrolled = []
        self.checkins = []
        self.revoked = set()

    def enroll(self, token, info):
        if self.enroll_errors:
            raise self.enroll_errors.pop(0)
        self.enrolled.append(info["hostname"])
        n = len(self.enrolled)
        return {"device_id": f"id-{n}", "device_key": f"fdd_{info['hostname']}"}

    def checkin(self, key, report):
        if key in self.revoked:
            raise DeviceKeyRejected("revoked")
        self.checkins.append(key)
        return {"status": "ok"}


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def make_sim(tmp_path, server, count=5, token="fde_demo", clock=None):
    clock = clock or FakeClock()
    sim = Simulator(build_fleet(count), server, StateFile(tmp_path / "state.json", SERVER),
                    token=token, interval=30, clock=clock, sleep=clock.sleep)
    return sim, clock


def test_enrolls_every_device_and_saves_the_keys(tmp_path):
    server = FakeServer()
    sim, _ = make_sim(tmp_path, server)

    sim.enroll_all()

    assert len(server.enrolled) == 5
    saved = StateFile(tmp_path / "state.json", SERVER).load()
    assert saved["LIB-PC-01"]["device_key"] == "fdd_LIB-PC-01"


def test_second_run_reuses_saved_devices_without_a_token(tmp_path):
    make_sim(tmp_path, FakeServer())[0].enroll_all()
    server = FakeServer()
    sim, _ = make_sim(tmp_path, server, token=None)

    sim.enroll_all()

    assert server.enrolled == []
    assert all(d.device_key for d in sim.fleet)


def test_state_for_a_different_server_is_ignored(tmp_path):
    make_sim(tmp_path, FakeServer())[0].enroll_all()
    other = StateFile(tmp_path / "state.json", "http://another-server")
    assert other.load() == {}


def test_waits_and_retries_when_the_server_rate_limits_enrollment(tmp_path):
    server = FakeServer(enroll_errors=[TemporaryError("slow down", retry_after=42)])
    sim, clock = make_sim(tmp_path, server, count=2)

    sim.enroll_all()

    assert clock.sleeps == [42]
    assert len(server.enrolled) == 2


def test_missing_token_explains_what_is_needed(tmp_path):
    sim, _ = make_sim(tmp_path, FakeServer(), token=None)
    with pytest.raises(EnrollmentRejected, match="5 device"):
        sim.enroll_all()


def test_check_ins_are_spread_out_over_the_interval(tmp_path):
    server = FakeServer()
    sim, clock = make_sim(tmp_path, server, count=5)
    sim.enroll_all()
    sim.schedule()

    assert sim.step() == 1  # only the first device is due straight away
    clock.now += 30
    assert sim.step() == 5  # after one interval, everyone has reported


def test_revoked_device_is_dropped_from_the_simulation(tmp_path):
    server = FakeServer()
    sim, clock = make_sim(tmp_path, server, count=3)
    sim.enroll_all()
    server.revoked.add("fdd_LIB-PC-02")
    sim.schedule()
    clock.now += 30

    sim.step()

    assert [d.hostname for d in sim.fleet] == ["LIB-PC-01", "LIB-PC-03"]


def test_fresh_flag_forgets_saved_keys(tmp_path, monkeypatch):
    from fleetdesk_agent import simulator as sim_module

    state = tmp_path / "state.json"
    state.write_text('{"server": "x", "devices": {}}', encoding="utf-8")
    monkeypatch.setattr(sim_module.Simulator, "enroll_all", lambda self: None)
    monkeypatch.setattr(sim_module.Simulator, "run", lambda self, duration=None: None)

    code = sim_module.main(["--server", SERVER, "--state-file", str(state), "--fresh"])

    assert code == 0
    assert not state.exists()


def test_run_for_a_while_sends_about_two_checkins_per_device_per_minute(tmp_path):
    server = FakeServer()
    sim, clock = make_sim(tmp_path, server, count=10)  # LIB-PC-01..10: incl. one flaky
    sim.enroll_all()

    sim.run(duration=300)  # 5 minutes on the fake clock

    assert 80 <= len(server.checkins) <= 110  # 10 devices x 10 check-ins, minus flaky gaps
