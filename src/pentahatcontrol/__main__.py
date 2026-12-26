"""Command line entry point."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
from pathlib import Path

from pentahatcontrol import __version__
from pentahatcontrol.config import DEFAULT_CONFIG_PATH, Config, ConfigError, load_config

COMMANDS = {
    "run": "run the service (used by systemd)",
    "check-config": "validate the configuration file",
    "diagnose": "print system and hardware information",
    "test-fan": "step the fan through all speeds",
    "test-button": "report button presses without shutting down",
    "test-display": "show a test text on the display",
}


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="pentahatcontrol", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in COMMANDS.items():
        commands.add_parser(name, help=help_text)
    return parser.parse_args(argv)


def run_service(config: Config) -> int:
    from pentahatcontrol.app import run

    stop = threading.Event()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signal_number, lambda *_: stop.set())
    return run(config, stop)


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(argv)
    # systemd adds timestamps to the journal itself.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        config = load_config(arguments.config)
    except ConfigError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2

    if arguments.command == "run":
        return run_service(config)
    if arguments.command == "check-config":
        print(f"{arguments.config} is valid")
        return 0

    from pentahatcontrol import tools

    {
        "diagnose": tools.diagnose,
        "test-fan": tools.test_fan,
        "test-button": tools.test_button,
        "test-display": tools.test_display,
    }[arguments.command](config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
