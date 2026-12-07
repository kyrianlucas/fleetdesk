"""
The fake school fleet used by the simulator: 50 computers with believable
names, hardware and behaviour.

Most computers are healthy. A few have a "persona" that creates the kinds of
problems an IT team really sees, so the dashboard and automatic tickets have
something to show:

  normal        healthy; CPU jumps now and then, disk grows very slowly
  busy          healthy but working hard (yellow-ish numbers now and then)
  disk_full     disk stuck at 92-97%                    -> red, auto-ticket
  disk_filling  disk starts at 86% and fills up         -> yellow, then red
  ram_hog       RAM at 90-97% (too many browser tabs)   -> yellow
  cpu_stuck     CPU pinned at 93-99% (runaway process)  -> yellow
  flaky         drops offline for a few minutes, comes back (bad Wi-Fi)
  dead          reports for 2 minutes, then never again (unplugged)

Everything is generated from a seed, so the same seed always gives the same
fleet (same names, serial numbers...). That lets the simulator restart and
reuse the devices it already enrolled.
"""
import random
from dataclasses import dataclass, field

# (hostname prefix, how many, platform, manufacturer, model, persona overrides)
GROUPS = [
    ("LIB-PC", 10, "windows", "HP", "ProDesk 400 G7", {3: "disk_full", 7: "flaky"}),
    ("LAB1-PC", 12, "windows", "Dell Inc.", "OptiPlex 7010",
     {2: "cpu_stuck", 5: "ram_hog", 11: "busy"}),
    ("LAB2-PC", 12, "windows", "Dell Inc.", "OptiPlex 7000",
     {4: "disk_filling", 9: "ram_hog", 12: "dead"}),
    ("TCH-LAPTOP", 6, "windows", "Lenovo", "ThinkPad L14 Gen 3", {2: "flaky", 5: "ram_hog"}),
    ("ART-MAC", 4, "macos", "Apple", "iMac 24-inch", {1: "disk_full"}),
    ("OFFICE-PC", 4, "windows", "HP", "EliteDesk 800 G6", {3: "busy"}),
    ("SRV-LINUX", 2, "linux", "Dell Inc.", "PowerEdge T150", {}),
]

OS_VERSIONS = {
    "windows": ["Windows 11 Pro (build 10.0.22631)", "Windows 11 Education (build 10.0.26100)",
                "Windows 10 Pro (build 10.0.19045)"],
    "macos": ["macOS 15.2", "macOS 14.7"],
    "linux": ["Ubuntu 24.04.1 LTS", "Debian GNU/Linux 12 (bookworm)"],
}
USERS = ["amy.chen", "leo.park", "dana.jones", "m.garcia", "student", "j.okafor", "s.patel",
         "coach.b", "t.nguyen", "r.silva", "k.brown", "library"]
GiB = 1024**3

# Security findings an IT team really runs into, on a few specific machines.
SECURITY_PROBLEMS = {
    "OFFICE-PC-02": {"antivirus_enabled": False, "antivirus_up_to_date": None},  # AV switched off
    "TCH-LAPTOP-04": {"disk_encrypted": False},  # laptop with student data, not encrypted
    "LIB-PC-05": {"reboot_pending": True},
    "LAB1-PC-08": {"reboot_pending": True},
    "LAB2-PC-02": {"days_since_update": 47},  # missed weeks of updates
    "ART-MAC-03": {"firewall_enabled": False},
}


def security_for(hostname: str, platform: str, rng: random.Random) -> dict:
    """A healthy security picture for this kind of device, plus any planned problem."""
    known = platform == "windows"  # macOS/Linux: some checks can't be answered (None)
    security = {
        "antivirus_enabled": True if known else None,
        "antivirus_up_to_date": True if known else None,
        "firewall_enabled": True if platform != "linux" else None,
        "disk_encrypted": True,
        "reboot_pending": False if platform != "macos" else None,
        "days_since_update": rng.randint(1, 20) if platform != "macos" else None,
    }
    security.update(SECURITY_PROBLEMS.get(hostname, {}))
    return security


def clamp(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 1)


@dataclass
class SimDevice:
    hostname: str
    platform: str
    manufacturer: str
    hardware_model: str
    serial_number: str
    os_version: str
    persona: str
    ram_total_bytes: int
    disk_total_bytes: int
    cpu_base: float
    ram_base: float
    disk: float
    user: str
    started_at: float = 0.0  # when the simulator started this device (seconds)
    boot_time: float = 0.0
    offline_until: float = 0.0
    security: dict = field(default_factory=dict)
    # Filled in after enrollment:
    device_id: str | None = None
    device_key: str | None = None
    rng: random.Random = field(default_factory=random.Random, repr=False)

    def enroll_info(self, agent_version: str) -> dict:
        return {
            "hostname": self.hostname,
            "platform": self.platform,
            "os_version": self.os_version,
            "agent_version": agent_version,
            "manufacturer": self.manufacturer,
            "hardware_model": self.hardware_model,
            "serial_number": self.serial_number,
        }

    def is_offline_now(self, now: float) -> bool:
        """Read-only: is it currently 'switched off'? (Unlike is_online, changes nothing.)"""
        if self.persona == "dead":
            return now - self.started_at >= 120
        return now < self.offline_until

    def is_online(self, now: float) -> bool:
        """Does this device check in right now? (flaky / dead devices sometimes don't)
        Note: for flaky devices this may START a new offline period."""
        if self.persona == "dead":
            return now - self.started_at < 120
        if self.persona == "flaky":
            if now < self.offline_until:
                return False
            # About once every 10 minutes, drop off for 3-5 minutes.
            if self.rng.random() < 1 / 20:
                self.offline_until = now + self.rng.uniform(180, 300)
                self.boot_time = self.offline_until  # it comes back freshly rebooted
                return False
        return True

    def snapshot(self, now: float) -> dict:
        """One health report, moving a little from the last one (like a real computer)."""
        r = self.rng
        cpu = self.cpu_base + r.gauss(0, 6)
        if r.random() < 0.03:  # a short spike: someone opened a big app
            cpu += r.uniform(30, 55)
        ram = self.ram_base + r.gauss(0, 2.5)

        if self.persona == "cpu_stuck":
            cpu = r.uniform(93, 99)
        elif self.persona == "ram_hog":
            ram = r.uniform(90, 97)
        elif self.persona == "busy":
            cpu = self.cpu_base + r.gauss(0, 15)

        if self.persona == "disk_filling":
            self.disk = min(98.5, self.disk + 0.15)  # crosses 90% after ~10 minutes at 30s
        elif self.persona == "disk_full":
            self.disk = clamp(94.5 + r.gauss(0, 1.2))
        else:
            self.disk = min(99.0, self.disk + 0.002)

        return {
            "cpu_percent": clamp(cpu),
            "ram_percent": clamp(ram),
            "ram_total_bytes": self.ram_total_bytes,
            "disk_percent": clamp(self.disk),
            "disk_total_bytes": self.disk_total_bytes,
            "uptime_seconds": int(max(0, now - self.boot_time)),
            "os_version": self.os_version,
            "logged_in_user": self.user,
            "security": dict(self.security),
        }


def build_fleet(count: int = 50, seed: int = 42, now: float = 0.0) -> list[SimDevice]:
    """The first `count` devices of the fake school (max 50), always the same for a seed."""
    rng = random.Random(seed)
    devices = []
    for prefix, size, platform, maker, model, personas in GROUPS:
        for number in range(1, size + 1):
            persona = personas.get(number, "normal")
            disk_start = {"disk_full": 94.0, "disk_filling": 86.0}.get(persona, rng.uniform(30, 83))
            hostname = f"{prefix}-{number:02d}"
            devices.append(SimDevice(
                hostname=hostname,
                security=security_for(hostname, platform, rng),
                platform=platform,
                manufacturer=maker,
                hardware_model=model,
                serial_number=f"{maker[:2].upper()}{rng.randrange(10**7, 10**8)}",
                os_version=rng.choice(OS_VERSIONS[platform]),
                persona=persona,
                ram_total_bytes=rng.choice([8, 16, 16, 32]) * GiB,
                disk_total_bytes=rng.choice([256, 512, 512, 1024]) * GiB,
                cpu_base=rng.uniform(5, 30) if persona != "busy" else 55.0,
                ram_base=rng.uniform(35, 75),
                disk=disk_start,
                user=rng.choice(USERS) if platform != "linux" else "",
                started_at=now,
                boot_time=now - rng.uniform(600, 14 * 86400),  # up for 10 min to 2 weeks
                rng=random.Random(rng.random()),  # each device gets its own random stream
            ))
    return devices[:count]
