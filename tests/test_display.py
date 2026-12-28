import atexit
import sys
from types import SimpleNamespace

import pytest

from pentahatcontrol import display
from pentahatcontrol.config import DisplayConfig
from pentahatcontrol.gpio import GpioChip


class FakeSerial:
    open_count = 0

    def __init__(self, port, address):
        FakeSerial.open_count += 1

    def cleanup(self):
        FakeSerial.open_count -= 1


class FakeDevice:
    broken = False

    def __init__(self, serial, **kwargs):
        self._check()
        atexit.register(self.cleanup)

    def _check(self):
        if FakeDevice.broken:
            raise OSError("no answer")

    def display(self, image):
        self._check()

    def cleanup(self):
        pass


@pytest.fixture
def oled(lgpio, monkeypatch):
    serial_module = SimpleNamespace(i2c=FakeSerial)
    monkeypatch.setitem(sys.modules, "luma.core.interface.serial", serial_module)
    monkeypatch.setitem(sys.modules, "luma.oled.device", SimpleNamespace(ssd1306=FakeDevice))
    monkeypatch.setattr(display, "render", lambda lines, frame: None)
    FakeSerial.open_count = 0
    FakeDevice.broken = False
    return display.OledDisplay(GpioChip(lgpio), DisplayConfig())


def test_each_attempt_resets_the_display(oled, lgpio):
    FakeDevice.broken = True
    oled.show(["x"])
    oled.show(["x"])
    writes = [call[2] for call in lgpio.calls if call[:2] == ("write", 23)]
    assert writes == [0, 1, 0, 1]
    assert lgpio.levels[23] == 1


def test_missing_display_does_not_leak_handles(oled):
    FakeDevice.broken = True
    for _ in range(20):
        assert not oled.show(["x"])
    assert FakeSerial.open_count == 0


def test_display_recovers_and_releases_handles(oled):
    handlers = atexit._ncallbacks()
    for _ in range(5):
        FakeDevice.broken = False
        oled.show(["x"])
        assert FakeSerial.open_count == 1
        FakeDevice.broken = True
        oled.show(["x"])
        assert FakeSerial.open_count == 0
    assert atexit._ncallbacks() <= handlers
