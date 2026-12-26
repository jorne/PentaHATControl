"""Thin wrapper around lgpio for the Raspberry Pi 5 header pins."""

from __future__ import annotations

import glob
import importlib
import re
import time
from typing import Any

# The header pins of a Pi 5 belong to the RP1 chip. Its /dev/gpiochip number differs
# between kernel versions, so it is looked up by label.
HEADER_CHIP_LABEL = "pinctrl-rp1"


class GpioError(RuntimeError):
    pass


class GpioChip:
    """The GPIO chip that drives the 40-pin header."""

    def __init__(self, library: Any = None) -> None:
        self._lg = library or importlib.import_module("lgpio")
        self._handle = self._open_header_chip()

    def _open_header_chip(self) -> int:
        numbers = sorted(
            int(match.group(1))
            for path in glob.glob("/dev/gpiochip*")
            if (match := re.fullmatch(r"/dev/gpiochip(\d+)", path))
        )
        for number in numbers:
            try:
                handle = self._lg.gpiochip_open(number)
            except self._lg.error:
                continue
            label = self._lg.gpio_get_chip_info(handle)[3]
            if label == HEADER_CHIP_LABEL:
                return int(handle)
            self._lg.gpiochip_close(handle)
        raise GpioError(f"no GPIO chip labelled {HEADER_CHIP_LABEL}; is this a Raspberry Pi 5?")

    def claim_output(self, pin: int, level: int) -> None:
        self._lg.gpio_claim_output(self._handle, pin, level)

    def claim_input_pull_up(self, pin: int) -> None:
        self._lg.gpio_claim_input(self._handle, pin, self._lg.SET_PULL_UP)

    def read(self, pin: int) -> int:
        return int(self._lg.gpio_read(self._handle, pin))

    def write(self, pin: int, level: int) -> None:
        self._lg.gpio_write(self._handle, pin, level)

    def pwm(self, pin: int, frequency_hz: float, duty_percent: float) -> None:
        self._lg.tx_pwm(self._handle, pin, frequency_hz, duty_percent)

    def stop_pwm(self, pin: int) -> None:
        self._lg.tx_pwm(self._handle, pin, 0, 0)
        time.sleep(0.1)  # let the running PWM cycle finish before the pin is written

    def close(self) -> None:
        self._lg.gpiochip_close(self._handle)
