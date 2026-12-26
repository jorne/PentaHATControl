"""The service: runs fan control, button handling and the status display."""

from __future__ import annotations

import logging
import subprocess
import threading
from collections.abc import Callable
from typing import Protocol

from pentahatcontrol import network
from pentahatcontrol.button import ButtonMonitor, PowerKey
from pentahatcontrol.config import Config, NetworkConfig
from pentahatcontrol.display import OledDisplay
from pentahatcontrol.fan import Fan
from pentahatcontrol.gpio import GpioChip

log = logging.getLogger(__name__)


class Display(Protocol):
    def show(self, lines: list[str]) -> None: ...


def status_lines(config: NetworkConfig) -> list[str]:
    vpn = network.check_vpn(config)
    address = network.get_local_ip(config.interface)
    return [
        f"VPN: {vpn.value}",
        f"IP {address}" if address else f"{config.interface}: no IP",
    ]


def run_status_loop(display: Display, config: NetworkConfig, stop: threading.Event) -> None:
    previous: list[str] | None = None
    while not stop.is_set():
        lines = status_lines(config)
        # A check takes a few seconds; do not redraw a display that is being cleared.
        if stop.is_set():
            break
        if lines != previous:
            log.info("status: %s", " | ".join(lines))
            previous = lines
        display.show(lines)
        stop.wait(config.interval_s)


def is_system_shutting_down() -> bool:
    try:
        result = subprocess.run(
            ["systemctl", "is-system-running"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.stdout.strip() == "stopping"


def _start_thread(name: str, target: Callable[[], None]) -> threading.Thread:
    thread = threading.Thread(target=target, name=name, daemon=True)
    thread.start()
    return thread


def run(config: Config, stop: threading.Event) -> int:
    """Run until ``stop`` is set. Returns the process exit code."""
    chip = GpioChip()
    fan = Fan(chip, config.fan)
    display = OledDisplay(chip, config.display)
    status_thread: threading.Thread | None = None
    button_thread: threading.Thread | None = None
    power_key: PowerKey | None = None
    exit_code = 0

    try:
        try:
            power_key = PowerKey()
            monitor = ButtonMonitor(chip, config.button, power_key)
        except Exception:
            # Keep cooling even if the button cannot be used.
            log.exception("button disabled")
        else:
            button_thread = _start_thread("button", lambda: monitor.run(stop))

        display.show(["Starting..."])
        status_thread = _start_thread(
            "status", lambda: run_status_loop(display, config.network, stop)
        )

        while not stop.is_set():
            fan.update()
            threads = (status_thread, button_thread)
            if any(thread and not thread.is_alive() for thread in threads):
                log.error("a worker thread stopped unexpectedly, restarting the service")
                exit_code = 1
                break
            stop.wait(config.fan.interval_s)
    finally:
        stop.set()
        fan.stop(system_is_shutting_down=is_system_shutting_down())
        if status_thread is not None:
            status_thread.join(timeout=10)
        display.clear()
        # Last, because it waits for a button that is being held down.
        if button_thread is not None:
            button_thread.join(timeout=config.button.force_off_hold_s + 2)
        if power_key is not None:
            power_key.close()
        chip.close()
    return exit_code
