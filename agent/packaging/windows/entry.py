"""Entry point for the stand-alone fleetdesk-agent.exe (built with PyInstaller)."""
import sys

from fleetdesk_agent.cli import main

if __name__ == "__main__":
    sys.exit(main())
