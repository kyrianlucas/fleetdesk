"""
Command line:  fleetdesk-agent --server https://fleetdesk.example.org

Settings can also come from environment variables (handy for services):
  FLEETDESK_SERVER_URL, FLEETDESK_ENROLLMENT_TOKEN, FLEETDESK_STATE_DIR
"""
import argparse
import json
import logging
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from . import __version__
from .agent import Agent
from .client import AgentError, ApiClient
from .collector import collect_snapshot, device_info
from .security import CachedSecurity, security_info
from .state import StateError, StateStore, default_state_dir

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


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
    )

    if args.print_only:
        report = {**device_info(), **collect_snapshot(), "security": security_info()}
        print(json.dumps(report, indent=2))
        return 0

    if not args.server:
        parser.error("the server address is required (--server or FLEETDESK_SERVER_URL)")
    if is_insecure(args.server):
        log.warning(
            "Using plain HTTP to a remote server: the device key could be read on the "
            "network. Use https:// in production."
        )

    agent = Agent(
        client=ApiClient(args.server),
        store=StateStore(args.state_dir),
        enrollment_token=args.token,
        security=CachedSecurity(),  # antivirus, encryption, updates: re-checked hourly
    )
    try:
        ok = agent.run(max_cycles=1 if args.once else None)
    except (AgentError, StateError) as exc:
        # Problems retrying can't fix (revoked key, bad token...): stop and explain.
        log.error("%s", exc)
        return 2
    except KeyboardInterrupt:
        log.info("Stopped by user.")
        return 0
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
