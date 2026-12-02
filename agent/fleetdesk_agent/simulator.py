"""
fleetdesk-simulate: pretend to be 50 computers, for demos and screenshots.

It uses the REAL agent API client (enroll + check-in, with device keys), so
the server can't tell these apart from real agents. It just runs 50 of them in
one program instead of on 50 computers.

    fleetdesk-simulate --server http://localhost:8000 --token fde_...

The device keys are saved to a state file, so the next run reuses the same 50
devices instead of enrolling 50 new ones.
"""
import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

from . import __version__
from .client import ApiClient, DeviceKeyRejected, EnrollmentRejected, ReportRejected, TemporaryError
from .fleet import SimDevice, build_fleet

log = logging.getLogger("fleetdesk_simulator")

MAX_ENROLL_ATTEMPTS = 10


class StateFile:
    """{hostname: {"device_id": ..., "device_key": ...}} plus the server it belongs to."""

    def __init__(self, path: Path, server: str):
        self.path = Path(path)
        self.server = server

    def load(self) -> dict:
        if not self.path.exists():
            return {}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if data.get("server") != self.server:
            log.warning("State file belongs to %s, not %s: starting fresh", data.get("server"),
                        self.server)
            return {}
        return data.get("devices", {})

    def save(self, devices: list[SimDevice]) -> None:
        enrolled = {
            d.hostname: {"device_id": d.device_id, "device_key": d.device_key}
            for d in devices if d.device_key
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"server": self.server, "devices": enrolled}, indent=1),
                       encoding="utf-8")
        if os.name == "posix":
            os.chmod(tmp, 0o600)  # it holds device keys
        os.replace(tmp, self.path)


class Simulator:
    def __init__(self, fleet, client, state: StateFile, *, token=None, interval=30,
                 clock=time.monotonic, sleep=time.sleep):
        self.fleet = fleet
        self.client = client
        self.state = state
        self.token = token
        self.interval = interval
        self.clock = clock
        self.sleep = sleep
        self.next_due: dict[str, float] = {}

    # --- enrollment --------------------------------------------------------

    def enroll_all(self) -> None:
        saved = self.state.load()
        for device in self.fleet:
            if device.hostname in saved:
                device.device_id = saved[device.hostname]["device_id"]
                device.device_key = saved[device.hostname]["device_key"]
        missing = [d for d in self.fleet if not d.device_key]
        if missing and not self.token:
            raise EnrollmentRejected(
                f"{len(missing)} device(s) still need enrolling: give an enrollment token "
                "(--token or FLEETDESK_ENROLLMENT_TOKEN) with at least that many uses."
            )
        for number, device in enumerate(missing, start=1):
            self._enroll(device)
            self.state.save(self.fleet)  # save as we go: a crash doesn't lose progress
            log.info("Enrolled %s (%d/%d)", device.hostname, number, len(missing))
        log.info("%d devices ready (%d reused from %s)", len(self.fleet),
                 len(self.fleet) - len(missing), self.state.path)

    def _enroll(self, device: SimDevice) -> None:
        for _ in range(MAX_ENROLL_ATTEMPTS):
            try:
                result = self.client.enroll(self.token, device.enroll_info(__version__))
                device.device_id, device.device_key = result["device_id"], result["device_key"]
                return
            except TemporaryError as exc:
                # The server limits how fast one address can enroll (anti-guessing).
                # 50 enrollments trip that limit, so just wait as long as it asks.
                wait = exc.retry_after or 5
                log.info("Server busy (%s): waiting %.0fs before enrolling %s", exc, wait,
                         device.hostname)
                self.sleep(wait)
        raise TemporaryError(f"Gave up enrolling {device.hostname}")

    # --- running -----------------------------------------------------------

    def schedule(self) -> None:
        """Spread the first check-ins over one interval, so they don't all arrive at once."""
        start = self.clock()
        for index, device in enumerate(self.fleet):
            device.started_at = start
            device.boot_time += start
            self.next_due[device.hostname] = start + self.interval * index / len(self.fleet)

    def step(self) -> int:
        """Send every check-in that is due now. Returns how many were sent."""
        now = self.clock()
        sent = 0
        for device in list(self.fleet):
            if self.next_due.get(device.hostname, float("inf")) > now:
                continue
            self.next_due[device.hostname] = now + self.interval
            if not device.is_online(now):
                continue  # this device is "switched off" right now
            try:
                self.client.checkin(device.device_key, device.snapshot(now))
                sent += 1
            except DeviceKeyRejected:
                log.warning("%s was revoked by an admin: removing it from the simulation",
                            device.hostname)
                self.fleet.remove(device)
            except (TemporaryError, ReportRejected) as exc:
                log.warning("%s: %s", device.hostname, exc)
        return sent

    def run(self, duration: float | None = None) -> None:
        self.schedule()
        started = last_report = self.clock()
        sent_since_report = 0
        while duration is None or self.clock() - started < duration:
            sent_since_report += self.step()
            if self.clock() - last_report >= 60:
                offline = [d.hostname for d in self.fleet if d.is_offline_now(self.clock())]
                log.info("%d devices · %d check-ins in the last minute · offline now: %s",
                         len(self.fleet), sent_since_report, ", ".join(offline) or "none")
                last_report, sent_since_report = self.clock(), 0
            self.sleep(1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fleetdesk-simulate",
        description="Simulate a school's worth of computers reporting to FleetDesk (for demos).",
    )
    parser.add_argument("--server", default=os.environ.get("FLEETDESK_SERVER_URL"),
                        help="Server address (or FLEETDESK_SERVER_URL)")
    parser.add_argument("--token", default=os.environ.get("FLEETDESK_ENROLLMENT_TOKEN"),
                        help="Enrollment token with enough uses (first run only)")
    parser.add_argument("--count", type=int, default=50, choices=range(1, 51), metavar="1-50",
                        help="How many devices (default 50)")
    parser.add_argument("--interval", type=int, default=30,
                        help="Seconds between each device's check-ins (default 30)")
    parser.add_argument("--seed", type=int, default=42, help="Same seed = same fleet")
    default_state = os.environ.get("FLEETDESK_SIM_STATE", "fleetdesk-sim-state.json")
    parser.add_argument("--state-file", type=Path, default=Path(default_state),
                        help="Where the device keys are saved (default %(default)s)")
    parser.add_argument("--duration", type=float, help="Stop after this many seconds")
    parser.add_argument("--fresh", action="store_true",
                        help="Forget saved device keys and enroll everything again "
                             "(use after resetting the database)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s")

    if not args.server:
        parser.error("the server address is required (--server or FLEETDESK_SERVER_URL)")
    if args.interval < 10:
        parser.error("--interval must be at least 10 seconds (the server rate-limits check-ins)")
    if args.fresh:
        args.state_file.unlink(missing_ok=True)
        log.info("Starting fresh: forgot the saved device keys")

    simulator = Simulator(
        build_fleet(args.count, args.seed),
        ApiClient(args.server),
        StateFile(args.state_file, args.server),
        token=args.token,
        interval=args.interval,
    )
    try:
        simulator.enroll_all()
        log.info("Simulating %d devices, one check-in each every %ss. Ctrl+C to stop.",
                 len(simulator.fleet), args.interval)
        simulator.run(args.duration)
    except (EnrollmentRejected, TemporaryError) as exc:
        log.error("%s", exc)
        return 2
    except KeyboardInterrupt:
        log.info("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
