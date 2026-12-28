import atexit
import sys
from types import SimpleNamespace

import pytest

from pentahatcontrol import display
from pentahatcontrol.config import DisplayConfig
from pentahatcontrol.gpio import GpioChip


class FakeBus:
    open_count = 0

    def __init__(self, port):
        FakeBus.open_count += 1

    def close(self):
        FakeBus.open_count -= 1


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
    serial_module = SimpleNamespace(i2c=lambda bus, address: bus)
    monkeypatch.setitem(sys.modules, "smbus2", SimpleNamespace(SMBus=FakeBus))
    monkeypatch.setitem(sys.modules, "luma.core.interface.serial", serial_module)
    monkeypatch.setitem(sys.modules, "luma.oled.device", SimpleNamespace(ssd1306=FakeDevice))
    monkeypatch.setattr(display, "render", lambda lines, frame: None)
    FakeBus.open_count = 0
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
    assert FakeBus.open_count == 0


def test_display_recovers_and_releases_handles(oled):
    handlers = atexit._ncallbacks()
    for _ in range(5):
        FakeDevice.broken = False
        oled.show(["x"])
        assert FakeBus.open_count == 1
        FakeDevice.broken = True
        oled.show(["x"])
        assert FakeBus.open_count == 0
    assert atexit._ncallbacks() <= handlers


class RecordingBus:
    """Behaves like the HAT's display: short transfers only."""

    def __init__(self, port):
        self.sizes = []

    def write_i2c_block_data(self, address, register, data):
        self.sizes.append(len(data))

    def i2c_rdwr(self, *messages):
        raise OSError(121, "Remote I/O error")

    def close(self):
        pass


def test_image_is_sent_in_short_blocks(lgpio, monkeypatch):
    """Uses the real display library, so it only runs where that is installed."""
    pytest.importorskip("luma.oled.device")
    smbus2 = pytest.importorskip("smbus2")
    monkeypatch.setattr(smbus2, "SMBus", RecordingBus)
    oled = display.OledDisplay(GpioChip(lgpio), DisplayConfig())

    assert oled.show(["VPN: UP", "IP 192.168.1.182"])

    assert sum(oled._bus.sizes) >= display.WIDTH * display.HEIGHT // 8
    assert max(oled._bus.sizes) <= 32
    atexit.unregister(oled._device.cleanup)
