"""Commands for testing the hardware by hand."""

from __future__ import annotations

import glob
import os
import platform
import subprocess
import time
from pathlib import Path

from pentahatcontrol import network
from pentahatcontrol.button import POLL_INTERVAL_S, ButtonEvent, ButtonStateMachine
from pentahatcontrol.config import Config
from pentahatcontrol.display import OledDisplay
from pentahatcontrol.fan import Fan, read_temperature
from pentahatcontrol.gpio import GpioChip

SERVICE = "pentahatcontrol.service"


def _command_output(command: list[str]) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        return f"failed: {error}"
    return (result.stdout + result.stderr).strip() or "(no output)"


def _read(path: str) -> str:
    try:
        return Path(path).read_text().replace("\0", "").strip()
    except OSError as error:
        return f"unavailable ({error.strerror})"


def require_service_stopped() -> None:
    """The tests use the same pins as the service."""
    if _command_output(["systemctl", "is-active", SERVICE]) in ("active", "activating"):
        raise SystemExit(f"Stop the service first: sudo systemctl stop {SERVICE}")


def diagnose(config: Config) -> None:
    """Print everything needed to investigate a problem. Does not touch any pin."""
    vpn_ip = config.network.vpn_check_ip or "-"
    address = network.get_local_ip(config.network.interface)
    try:
        temperature = f"{read_temperature(config.fan.temperature_file):.1f} C"
    except (OSError, ValueError) as error:
        temperature = f"unavailable ({error})"

    print(f"model:       {_read('/proc/device-tree/model')}")
    print(f"kernel:      {platform.release()}")
    print(f"os:          {_read('/etc/os-release').splitlines()[0]}")
    print(f"gpio chips:  {_command_output(['gpiodetect'])}")
    print(f"i2c buses:   {', '.join(sorted(glob.glob('/dev/i2c-*'))) or 'none'}")
    print(f"uinput:      {'present' if os.path.exists('/dev/uinput') else 'missing'}")
    print(f"display:     {_probe_display(config)}")
    print(f"temperature: {temperature}")
    print(f"ip:          {config.network.interface} = {address or 'none'}")
    print(f"vpn:         {vpn_ip} = {network.check_vpn(config.network).value}")
    print(f"service:     {_command_output(['systemctl', 'is-active', SERVICE])}")
    print("recent log:")
    print(_command_output(["journalctl", "-u", SERVICE, "-n", "30", "--no-pager"]))


def _probe_display(config: Config) -> str:
    address = config.display.i2c_address
    try:
        from smbus2 import SMBus

        with SMBus(config.display.i2c_bus) as bus:
            bus.read_byte(address)
    except Exception as error:
        return f"no answer at {address:#04x} ({error}); try test-display, which releases reset"
    return f"answers at {address:#04x}"


def test_fan(config: Config) -> None:
    require_service_stopped()
    chip = GpioChip()
    fan = Fan(chip, config.fan)
    try:
        for speed in (100, 75, 50, 25, 0):
            print(f"fan speed {speed}% for 8 seconds", flush=True)
            fan.set_speed(speed)
            time.sleep(8)
    finally:
        fan.stop(system_is_shutting_down=False)
        chip.close()
    print("done, fan left at full speed")


def test_button(config: Config, duration_s: float = 30) -> None:
    """Report button events without sending a power key, so nothing shuts down."""
    require_service_stopped()
    chip = GpioChip()
    chip.claim_input_pull_up(config.button.gpio)
    state = ButtonStateMachine(config.button.force_off_hold_s)
    print(f"press the button; testing for {duration_s:.0f} seconds, nothing will shut down")
    end = time.monotonic() + duration_s
    try:
        while (now := time.monotonic()) < end:
            event = state.sample(chip.read(config.button.gpio) == 0, now)
            if event is ButtonEvent.FORCE_OFF:
                print("long hold detected (the service would force power off now)", flush=True)
            elif event is not None:
                print(event.name.lower(), flush=True)
            time.sleep(POLL_INTERVAL_S)
    finally:
        chip.close()


def test_display(config: Config) -> None:
    require_service_stopped()
    chip = GpioChip()
    display = OledDisplay(chip, config.display)
    try:
        display.show(["Display test", "IP 255.255.255.255"])
        print("two lines should be visible for 10 seconds")
        time.sleep(10)
    finally:
        display.clear()
        chip.close()
