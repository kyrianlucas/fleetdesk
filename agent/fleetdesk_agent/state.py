"""
Saves the device key after enrollment, so the agent remembers it after a restart.

The key is a secret, so the file is protected:
  - macOS/Linux: permissions 600 (only the owner can read it)
  - Windows: it lives in the user's own AppData folder, which other
    non-admin users can't read. A production install would run the agent as
    a Windows service and keep the file under ProgramData with an ACL.
"""
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

STATE_FILENAME = "agent-state.json"


class StateError(Exception):
    pass


@dataclass
class AgentState:
    device_id: str
    device_key: str


def default_state_dir() -> Path:
    """The normal place for app data on each OS."""
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "FleetDesk"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "FleetDesk"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "fleetdesk"


class StateStore:
    def __init__(self, directory: Path):
        self.path = Path(directory) / STATE_FILENAME

    def load(self) -> AgentState | None:
        """Return the saved state, or None if the agent was never enrolled."""
        if not self.path.exists():
            return None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return AgentState(device_id=data["device_id"], device_key=data["device_key"])
        except (ValueError, KeyError, TypeError) as exc:
            raise StateError(
                f"State file {self.path} is damaged. Delete it and enroll again."
            ) from exc

    def save(self, state: AgentState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary file first, then swap it in. If the computer
        # loses power halfway, we never end up with a half-written key file.
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(state), indent=2), encoding="utf-8")
        if os.name == "posix":
            os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
