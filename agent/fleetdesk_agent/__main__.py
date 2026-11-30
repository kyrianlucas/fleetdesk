"""Allows `python -m fleetdesk_agent`."""
import sys

from .cli import main

sys.exit(main())
