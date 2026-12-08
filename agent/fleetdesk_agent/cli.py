"""
Command line:  fleetdesk-agent --server https://fleetdesk.example.org

Settings can also come from environment variables (handy for services):
  FLEETDESK_SERVER_URL, FLEETDESK_ENROLLMENT_TOKEN, FLEETDESK_STATE_DIR

As a background service (what the installers set up):
  fleetdesk-agent --service --config C:\\ProgramData\\FleetDesk\\agent.json
                  --state-dir C:\\ProgramData\\FleetDesk
                  --log-file C:\\ProgramData\\FleetDesk\\agent.log
"""
import argparse
import json
import logging
import logging.handlers
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from . import __version__
from .agent import Agent
from .client import AgentError, ApiClient
from .collector import collect_snapshot, device_info
from .config import ConfigError, forget_enrollment_token, load_config
from .security import CachedSecurity, security_info
from .state import StateError, StateStore, default_state_dir

LOG_FILE_MAX_BYTES = 1_000_000  # keep at most ~4 MB of logs: agent.log + 3 old copies
LOG_FILE_BACKUPS = 3

log = logging.getLogger("fleetdesk_agent")

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fleetdesk-agent",
        description="Report this computer's health to a FleetDesk server.",
    )
    parser.add_argument(
        "--server",
        default=os.environ.get("FLEETDESK_SERVER_URL"),
        help="Server address, e.g. https://fleetdesk.example.org (or FLEETDESK_SERVER_URL)",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("FLEETDESK_ENROLLMENT_TOKEN"),
        help=(
            "Enrollment token, only needed the first time. Prefer the "
            "FLEETDESK_ENROLLMENT_TOKEN variable: command-line arguments can be "
            "seen by other users in the process list."
        ),
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=Path(os.environ.get("FLEETDESK_STATE_DIR") or default_state_dir()),
        help="Folder where the device key is stored (default: %(default)s)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="JSON file with server_url and enrollment_token (written by the installers). "
             "Command-line options win over it.",
    )
    parser.add_argument("--log-file", type=Path, help="Also write logs here (rotated at 1 MB)")
    parser.add_argument(
        "--service",
        action="store_true",
        help="Running as a background service: problems that retrying can't fix (revoked "
             "key, bad token) end the agent with exit code 0, so the service manager does "
             "not restart it over and over. It tries again at the next boot.",
    )
    parser.add_argument("--once", action="store_true", help="Check in once, then exit")
    parser.add_argument(
        "--print",
        dest="print_only",
        action="store_true",
        help="Only print this computer's health as JSON. Sends nothing.",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="More detailed logs")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def is_insecure(server_url: str) -> bool:
    """Plain http:// is only acceptable when talking to this same computer."""
    parsed = urlparse(server_url)
    return parsed.scheme == "http" and parsed.hostname not in LOCAL_HOSTS


def setup_logging(verbose: bool, log_file: Path | None) -> None:
    handlers = [logging.StreamHandler()]
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.handlers.RotatingFileHandler(
            log_file, maxBytes=LOG_FILE_MAX_BYTES, backupCount=LOG_FILE_BACKUPS, encoding="utf-8"
        ))
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        handlers=handlers,
        force=True,  # replace any earlier setup (matters when main() runs more than once)
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(args.verbose, args.log_file)

    if args.print_only:
        report = {**device_info(), **collect_snapshot(), "security": security_info()}
        print(json.dumps(report, indent=2))
        return 0

    # Settings from the config file, unless given on the command line / environment.
    config = {}
    if args.config is not None:
        try:
            config = load_config(args.config)
        except ConfigError as exc:
            log.error("%s", exc)
            return 0 if args.service else 2
    server = args.server or config.get("server_url")
    token = args.token or config.get("enrollment_token")

    if not server:
        parser.error("the server address is required (--server, FLEETDESK_SERVER_URL "
                     "or server_url in --config)")
    if is_insecure(server):
        log.warning(
            "Using plain HTTP to a remote server: the device key could be read on the "
            "network. Use https:// in production."
        )

    def on_enrolled():
        # The token has done its job: don't leave it lying around in the config file.
        if args.config is not None and "enrollment_token" in config:
            forget_enrollment_token(args.config)
            log.info("Removed the used enrollment token from %s", args.config)

    agent = Agent(
        client=ApiClient(server),
        store=StateStore(args.state_dir),
        enrollment_token=token,
        security=CachedSecurity(),  # antivirus, encryption, updates: re-checked hourly
        on_enrolled=on_enrolled,
    )
    log.info("FleetDesk agent %s starting (server %s)", __version__, server)
    try:
        ok = agent.run(max_cycles=1 if args.once else None)
    except (AgentError, StateError) as exc:
        # Problems retrying can't fix (revoked key, bad token...): stop and explain.
        log.error("%s", exc)
        if args.service:
            log.error("Stopping. A technician needs to fix this (see the message above); "
                      "the agent will try again after the next restart.")
            return 0
        return 2
    except KeyboardInterrupt:
        log.info("Stopped by user.")
        return 0
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
