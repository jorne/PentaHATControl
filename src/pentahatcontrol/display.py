"""Rendering of the 128x32 OLED display."""

from __future__ import annotations

import atexit
import logging
import time
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from pentahatcontrol.config import DisplayConfig
from pentahatcontrol.gpio import GpioChip

log = logging.getLogger(__name__)

WIDTH = 128
HEIGHT = 32
LINE_HEIGHT = 15
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
FONT_SIZE = 11
# Small shifts, applied in turn, to spread OLED wear over neighbouring pixels.
PIXEL_SHIFTS = ((0, 0), (1, 0), (2, 1), (1, 2), (0, 1))
# How long reset is held low, and how long the display gets to start afterwards.
RESET_DELAY_S = 0.01


def render(lines: list[str], frame: int = 0) -> Image.Image:
    """Draw up to two lines of text."""
    image = Image.new("1", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT_PATH, FONT_SIZE)
    shift_x, shift_y = PIXEL_SHIFTS[frame % len(PIXEL_SHIFTS)]
    for row, text in enumerate(lines[:2]):
        draw.text((shift_x, shift_y + row * LINE_HEIGHT), text, font=font, fill=1)
    return image


class OledDisplay:
    """SSD1306 display on I2C.

    Errors are logged and the display is initialised again on the next update, so
    that a display problem never stops the button from working.
    """

    def __init__(self, chip: GpioChip, config: DisplayConfig) -> None:
        self._chip = chip
        self._config = config
        self._device: Any = None
        self._bus: Any = None
        self._failing = False
        self._frame = 0
        try:
            chip.claim_output(config.reset_gpio, 1)
        except Exception as error:
            log.error("cannot control display reset pin: %s", error)

    def _reset(self) -> None:
        self._chip.write(self._config.reset_gpio, 0)
        time.sleep(RESET_DELAY_S)
        self._chip.write(self._config.reset_gpio, 1)
        time.sleep(RESET_DELAY_S)

    def _open(self) -> Any:
        from luma.core.interface.serial import i2c
        from luma.oled.device import ssd1306
        from smbus2 import SMBus

        self._reset()
        self._bus = SMBus(self._config.i2c_bus)
        # Given a bus, luma sends the image in blocks of 32 bytes. When it opens the bus
        # itself it uses one large transfer, which the HAT's display does not accept.
        serial = i2c(bus=self._bus, address=self._config.i2c_address)
        rotate = 2 if self._config.rotate else 0
        return ssd1306(serial, width=WIDTH, height=HEIGHT, rotate=rotate)

    def _close(self) -> None:
        """Release the I2C file handle, which luma leaves to the owner of the bus."""
        if self._device is not None:
            atexit.unregister(self._device.cleanup)
            self._device = None
        if self._bus is not None:
            self._bus.close()
            self._bus = None

    def show(self, lines: list[str]) -> bool:
        """Draw the lines. Returns False if the display could not be written."""
        try:
            if self._device is None:
                self._device = self._open()
            self._device.display(render(lines, self._frame))
        except Exception as error:  # luma raises its own types on top of OSError
            if not self._failing:
                log.error("display unavailable, will keep retrying: %s", error)
            self._failing = True
            self._close()
            return False
        if self._failing:
            log.info("display is working again")
        self._failing = False
        self._frame += 1
        return True

    def clear(self) -> None:
        if self._device is None:
            return
        try:
            self._device.clear()
            self._device.hide()
        except Exception as error:
            log.warning("cannot clear display: %s", error)
