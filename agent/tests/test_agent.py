"""The main loop, tested with a fake server client and a fake clock."""
import pytest

from fleetdesk_agent.agent import MAX_BACKOFF, Agent
from fleetdesk_agent.client import (
    AgentError,
    DeviceKeyRejected,
    EnrollmentRejected,
    ReportRejected,
    TemporaryError,
)
from fleetdesk_agent.state import AgentState, StateStore


class FakeClient:
    """Pretends to be the server. `checkin_results` is a script of what happens each time."""

    def __init__(self, checkin_results=None, enroll_result=None):
        self.checkin_results = list(checkin_results or [])
        self.enroll_result = enroll_result or {
            "device_id": "dev-1",
            "device_key": "fdd_new",
            "checkin_interval_seconds": 30,
        }
        self.enroll_calls = []
        self.checkin_calls = []

    def enroll(self, token, info):
        self.enroll_calls.append((token, info))
        if isinstance(self.enroll_result, Exception):
            raise self.enroll_result
        return self.enroll_result

    def checkin(self, key, snapshot):
        self.checkin_calls.append((key, snapshot))
        result = self.checkin_results.pop(0) if self.checkin_results else {"status": "ok"}
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def store(tmp_path):
    return StateStore(tmp_path)


def make_agent(client, store, token="fde_token", sleeps=None):
    sleeps = sleeps if sleeps is not None else []
    return Agent(
        client=client,
        store=store,
        enrollment_token=token,
        collect=lambda: {"cpu_percent": 1},
        info=lambda: {"hostname": "TEST"},
        sleep=sleeps.append,  # record how long it WOULD sleep instead of sleeping
        rng=lambda: 1.0,  # no randomness: jitter factor is always 1.0
    )


def test_first_run_enrolls_saves_key_and_checks_in(store):
    client = FakeClient()
    assert make_agent(client, store).run(max_cycles=1) is True

    assert len(client.enroll_calls) == 1
    assert store.load() == AgentState(device_id="dev-1", device_key="fdd_new")
    assert client.checkin_calls[0][0] == "fdd_new"


def test_restart_reuses_saved_key_without_enrolling_again(store):
    store.save(AgentState(device_id="dev-1", device_key="fdd_saved"))
    client = FakeClient()

    make_agent(client, store, token=None).run(max_cycles=1)

    assert client.enroll_calls == []
    assert client.checkin_calls[0][0] == "fdd_saved"


def test_not_enrolled_and_no_token_explains_what_to_do(store):
    with pytest.raises(AgentError, match="enrollment token"):
        make_agent(FakeClient(), store, token=None).run(max_cycles=1)


def test_bad_enrollment_token_stops_the_agent(store):
    client = FakeClient(enroll_result=EnrollmentRejected("bad token"))
    with pytest.raises(EnrollmentRejected):
        make_agent(client, store).run(max_cycles=3)
    assert store.load() is None


def test_revoked_key_stops_the_agent_instead_of_retrying(store):
    store.save(AgentState(device_id="dev-1", device_key="fdd_revoked"))
    client = FakeClient(checkin_results=[DeviceKeyRejected("revoked")])

    with pytest.raises(DeviceKeyRejected):
        make_agent(client, store).run(max_cycles=5)
    assert len(client.checkin_calls) == 1  # gave up straight away
    assert client.enroll_calls == []  # and did NOT quietly re-enroll


def test_waits_the_normal_interval_between_good_checkins(store):
    sleeps = []
    make_agent(FakeClient(), store, sleeps=sleeps).run(max_cycles=3)
    assert sleeps == [30, 30]  # no sleep after the final cycle


def test_server_can_change_the_interval(store):
    sleeps = []
    client = FakeClient(checkin_results=[{"checkin_interval_seconds": 60}])
    make_agent(client, store, sleeps=sleeps).run(max_cycles=2)
    assert sleeps == [60]


def test_backoff_doubles_after_each_failure_then_resets(store):
    sleeps = []
    down = TemporaryError("server down")
    client = FakeClient(checkin_results=[down, down, down, {"status": "ok"}, {"status": "ok"}])

    make_agent(client, store, sleeps=sleeps).run(max_cycles=5)

    assert sleeps == [30, 60, 120, 30]  # grows while failing, back to normal after success


def test_backoff_never_exceeds_five_minutes(store):
    agent = make_agent(FakeClient(), store)
    assert agent.backoff_delay(20) == MAX_BACKOFF


def test_jitter_spreads_retries_between_half_and_full_delay(store):
    agent = make_agent(FakeClient(), store)
    agent.rng = lambda: 0.0
    assert agent.backoff_delay(2) == 30  # 50% of 60
    agent.rng = lambda: 1.0
    assert agent.backoff_delay(2) == 60  # 100% of 60


def test_retry_after_from_server_wins_over_backoff(store):
    sleeps = []
    client = FakeClient(checkin_results=[TemporaryError("slow down", retry_after=17)])
    make_agent(client, store, sleeps=sleeps).run(max_cycles=2)
    assert sleeps == [17]


def test_server_down_during_enrollment_is_retried(store):
    client = FakeClient(enroll_result=TemporaryError("down"))
    ok = make_agent(client, store).run(max_cycles=1)
    assert ok is False
    assert store.load() is None


def test_rejected_report_is_logged_and_agent_carries_on(store):
    sleeps = []
    client = FakeClient(checkin_results=[ReportRejected("bad data"), {"status": "ok"}])

    ok = make_agent(client, store, sleeps=sleeps).run(max_cycles=2)

    assert ok is True
    assert sleeps == [30]
