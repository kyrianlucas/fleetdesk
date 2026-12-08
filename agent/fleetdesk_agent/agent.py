"""
The agent's main loop:

    enroll once (if needed)  ->  [collect health -> send -> wait 30s] forever

When the server can't be reached, the agent waits longer after each failure
(30s, 60s, 120s ... up to 5 minutes). This is called "exponential backoff".
It stops 50 agents from flooding a server that is trying to restart.
"""
import logging
import random
import time
from collections.abc import Callable

from .client import AgentError, ApiClient, ReportRejected, TemporaryError
from .collector import collect_snapshot, device_info
from .state import AgentState, StateStore

log = logging.getLogger("fleetdesk_agent")

DEFAULT_INTERVAL = 30
MAX_BACKOFF = 300  # 5 minutes


class Agent:
    def __init__(
        self,
        *,
        client: ApiClient,
        store: StateStore,
        enrollment_token: str | None = None,
        collect: Callable[[], dict] = collect_snapshot,
        info: Callable[[], dict] = device_info,
        sleep: Callable[[float], None] = time.sleep,
        rng: Callable[[], float] = random.random,
        interval: int = DEFAULT_INTERVAL,
        security: Callable[[], dict] | None = None,
        on_enrolled: Callable[[], None] | None = None,
    ):
        # collect/info/sleep/rng can be swapped out in tests, so tests never
        # really wait 30 seconds or depend on the real computer.
        self.client = client
        self.store = store
        self.enrollment_token = enrollment_token
        self.collect = collect
        self.info = info
        self.sleep = sleep
        self.rng = rng
        self.interval = interval
        # Security checks (antivirus, encryption, updates...). Slow, so the caller
        # passes a cached version that re-checks at most once an hour.
        self.security = security
        # Called once, right after a successful enrollment (e.g. to delete the used token).
        self.on_enrolled = on_enrolled

    # --- steps -------------------------------------------------------------

    def ensure_enrolled(self) -> AgentState:
        state = self.store.load()
        if state is not None:
            return state
        if not self.enrollment_token:
            raise AgentError(
                "This computer isn't enrolled yet. Provide an enrollment token "
                "(FLEETDESK_ENROLLMENT_TOKEN, --token, or enrollment_token in --config)."
            )
        result = self.client.enroll(self.enrollment_token, self.info())
        state = AgentState(device_id=result["device_id"], device_key=result["device_key"])
        self.store.save(state)
        self._use_server_interval(result)
        log.info("Enrolled as device %s. Key saved to %s", state.device_id, self.store.path)
        if self.on_enrolled is not None:
            self.on_enrolled()
        return state

    def checkin_once(self, state: AgentState) -> None:
        report = self.collect()
        if self.security is not None:
            report["security"] = self.security()
        result = self.client.checkin(state.device_key, report)
        self._use_server_interval(result)

    def backoff_delay(self, failures: int) -> float:
        """Wait time after `failures` failures in a row, with random "jitter"."""
        base = min(self.interval * 2 ** (failures - 1), MAX_BACKOFF)
        # Jitter: wait between 50% and 100% of `base`, so agents that all lost
        # the network together don't all retry in the exact same second.
        return base * (0.5 + self.rng() / 2)

    # --- loop --------------------------------------------------------------

    def run(self, max_cycles: int | None = None) -> bool:
        """
        Run forever (or `max_cycles` times). Returns True if the last cycle worked.

        DeviceKeyRejected / EnrollmentRejected are NOT caught: retrying won't fix
        them, so they stop the agent and a human has to look.
        """
        failures = 0
        cycles = 0
        state = None
        ok = False

        while max_cycles is None or cycles < max_cycles:
            cycles += 1
            try:
                if state is None:
                    state = self.ensure_enrolled()
                self.checkin_once(state)
                failures, ok = 0, True
                delay = self.interval
                log.info("Check-in OK. Next one in %ss", delay)
            except TemporaryError as exc:
                failures, ok = failures + 1, False
                delay = exc.retry_after or self.backoff_delay(failures)
                log.warning("%s. Retrying in %.0fs (failure #%d)", exc, delay, failures)
            except ReportRejected as exc:
                ok = False
                delay = self.interval
                log.error("%s", exc)

            if max_cycles is None or cycles < max_cycles:
                self.sleep(delay)
        return ok

    def _use_server_interval(self, result: dict) -> None:
        # The server can tell agents to report more or less often.
        interval = result.get("checkin_interval_seconds")
        if isinstance(interval, int) and interval > 0:
            self.interval = interval
