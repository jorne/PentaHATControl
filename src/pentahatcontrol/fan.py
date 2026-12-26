"""Temperature based fan control."""

from __future__ import annotations

import logging
from pathlib import Path

from pentahatcontrol.config import FanConfig, FanStep
from pentahatcontrol.gpio import GpioChip

log = logging.getLogger(__name__)

FULL_SPEED = 100.0


class FanCurve:
    """Translate a temperature into a fan speed, with hysteresis when cooling down."""

    def __init__(self, steps: tuple[FanStep, ...], hysteresis_c: float) -> None:
        self._steps = steps
        self._hysteresis_c = hysteresis_c
        self._speed = 0.0

    def update(self, temperature_c: float) -> float:
        rising = self._lookup(temperature_c)
        if rising > self._speed:
            self._speed = rising
        else:
            # Only slow down once the temperature is clearly below the threshold.
            self._speed = min(self._speed, self._lookup(temperature_c + self._hysteresis_c))
        return self._speed

    def _lookup(self, temperature_c: float) -> float:
        speed = 0.0
        for step in self._steps:
            if temperature_c >= step.temperature_c:
                speed = step.speed_percent
        return speed


def read_temperature(path: str) -> float:
    """Return the processor temperature in degrees Celsius."""
    return int(Path(path).read_text().strip()) / 1000


class Fan:
    """The fan on the HAT, driven with software PWM. A high pin level means on."""

    def __init__(self, chip: GpioChip, config: FanConfig) -> None:
        self._chip = chip
        self._config = config
        self._curve = FanCurve(config.steps, config.hysteresis_c)
        self._speed: float | None = None
        chip.claim_output(config.gpio, 1)  # full speed until the first measurement

    def update(self) -> None:
        try:
            temperature = read_temperature(self._config.temperature_file)
        except (OSError, ValueError) as error:
            log.error("cannot read temperature, running fan at full speed: %s", error)
            self.set_speed(FULL_SPEED)
            return
        speed = self._curve.update(temperature)
        if speed != self._speed:
            log.info("temperature %.1f C, fan speed %.0f%%", temperature, speed)
            self.set_speed(speed)

    def set_speed(self, percent: float) -> None:
        if percent != self._speed:
            self._chip.pwm(self._config.gpio, self._config.pwm_frequency_hz, percent)
            self._speed = percent

    def stop(self, *, system_is_shutting_down: bool) -> None:
        """Leave the pin in a steady state.

        Off when the machine powers down. Otherwise full speed, so that a stopped
        service can never cause overheating.
        """
        self._chip.stop_pwm(self._config.gpio)
        self._chip.write(self._config.gpio, 0 if system_is_shutting_down else 1)
        self._speed = None
