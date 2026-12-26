"""Make the HAT button behave like the Raspberry Pi 5 power button.

Press and release are forwarded as KEY_POWER events of a virtual input device, so
systemd-logind applies its normal HandlePowerKey settings. The onboard button can
also cut power when held; this is imitated with a forced power off.
"""

from __future__ import annotations

import logging
import subprocess
import threading
import time
from collections.abc import Callable
from enum import Enum, auto
from typing import Any

from pentahatcontrol.config import ButtonConfig
from pentahatcontrol.gpio import GpioChip

log = logging.getLogger(__name__)

POLL_INTERVAL_S = 0.02
DEBOUNCE_S = 0.04
FORCE_OFF_COMMAND = ["systemctl", "poweroff", "--force", "--force"]


class ButtonEvent(Enum):
    PRESS = auto()
    RELEASE = auto()
    FORCE_OFF = auto()


class ButtonStateMachine:
    """Debounce raw samples and detect a long hold."""

    def __init__(self, force_off_hold_s: float) -> None:
        self._force_off_hold_s = force_off_hold_s
        self.is_pressed = False
        self._armed = False  # ignore a button that is already down at start-up
        self._candidate = False
        self._candidate_since = 0.0
        self._pressed_since = 0.0
        self._force_off_sent = False

    def sample(self, pressed: bool, now: float) -> ButtonEvent | None:
        if not self._armed:
            self._armed = not pressed
            return None

        if pressed != self._candidate:
            self._candidate = pressed
            self._candidate_since = now

        if self._candidate != self.is_pressed and now - self._candidate_since >= DEBOUNCE_S:
            self.is_pressed = self._candidate
            if self.is_pressed:
                self._pressed_since = self._candidate_since
                self._force_off_sent = False
                return ButtonEvent.PRESS
            return ButtonEvent.RELEASE

        if (
            self.is_pressed
            and pressed
            and self._force_off_hold_s > 0
            and not self._force_off_sent
            and now - self._pressed_since >= self._force_off_hold_s
        ):
            self._force_off_sent = True
            return ButtonEvent.FORCE_OFF
        return None


class PowerKey:
    """Virtual input device that only has a power key."""

    def __init__(self, evdev: Any = None) -> None:
        if evdev is None:
            import evdev
        self._ecodes = evdev.ecodes
        self._device = evdev.UInput(
            {self._ecodes.EV_KEY: [self._ecodes.KEY_POWER]},
            name="pentahatcontrol power button",
        )

    def set_pressed(self, pressed: bool) -> None:
        self._device.write(self._ecodes.EV_KEY, self._ecodes.KEY_POWER, int(pressed))
        self._device.syn()

    def close(self) -> None:
        self._device.close()


def force_power_off() -> None:
    log.warning("button held, forcing power off")
    subprocess.run(FORCE_OFF_COMMAND, check=False)


class ButtonMonitor:
    """Poll the button pin and forward its events."""

    def __init__(
        self,
        chip: GpioChip,
        config: ButtonConfig,
        power_key: PowerKey,
        force_off: Callable[[], None] = force_power_off,
    ) -> None:
        self._chip = chip
        self._pin = config.gpio
        self._power_key = power_key
        self._force_off = force_off
        self._state = ButtonStateMachine(config.force_off_hold_s)
        chip.claim_input_pull_up(config.gpio)

    def poll(self, now: float) -> None:
        pressed = self._chip.read(self._pin) == 0  # the button pulls the pin low
        event = self._state.sample(pressed, now)
        if event is ButtonEvent.PRESS:
            log.info("button pressed")
            self._power_key.set_pressed(True)
        elif event is ButtonEvent.RELEASE:
            log.info("button released")
            self._power_key.set_pressed(False)
        elif event is ButtonEvent.FORCE_OFF:
            self._force_off()

    def run(self, stop: threading.Event) -> None:
        # A press starts a shutdown, which stops this service. Keep watching while the
        # button is still down so that a long hold can still force the power off.
        while not stop.is_set() or self._state.is_pressed:
            self.poll(time.monotonic())
            time.sleep(POLL_INTERVAL_S)
