"""
Optional config file, used when the agent runs as a background service.

A service has no terminal to type arguments into, and putting the enrollment
token on the command line would show it to anyone who lists processes. So the
installer writes a small JSON file into a folder only SYSTEM / root and
administrators can read:

    {"server_url": "https://fleetdesk.school.org", "enrollment_token": "fde_..."}

Once the computer has enrolled, the token isn't needed any more, so the agent
deletes it from the file (forget_enrollment_token). Less secret lying around.
"""
import json
import os
from pathlib import Path

KNOWN_KEYS = {"server_url", "enrollment_token"}


class ConfigError(Exception):
    pass


def load_config(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))  # -sig: tolerate a BOM
    except FileNotFoundError as exc:
        raise ConfigError(f"Config file {path} not found.") from exc
    except ValueError as exc:
        raise ConfigError(f"Config file {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Config file {path} must contain a JSON object.")
    unknown = set(data) - KNOWN_KEYS
    if unknown:
        raise ConfigError(f"Unknown setting(s) in {path}: {', '.join(sorted(unknown))}")
    return data


def forget_enrollment_token(path: Path) -> None:
    """Remove the (now used) enrollment token from the config file."""
    path = Path(path)
    data = load_config(path)
    if "enrollment_token" not in data:
        return
    del data["enrollment_token"]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)  # same folder, so it keeps the folder's locked-down permissions
