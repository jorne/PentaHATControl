"""The whole service with faked hardware."""

import sys
import threading
import time
from pathlib import Path
from typing import ClassVar

import pytest
from fakes import FAKE_EVDEV, FakeUInput

from pentahatcontrol import app, display, network
from pentahatcontrol.__main__ import main
from pentahatcontrol.config import Config, FanConfig, NetworkConfig

needs_font = pytest.mark.skipif(not Path(display.FONT_PATH).exists(), reason="font not installed")


class FakeOled:
    frames: ClassVar[list[list[str]]] = []

    def __init__(self, chip, config):
        pass

    def show(self, lines):
        FakeOled.frames.append(lines)

    def clear(self):
        FakeOled.frames.append([])


@pytest.fixture
def service(lgpio, monkeypatch, tmp_path):
    sensor = tmp_path / "temp"
    sensor.write_text("60000")
    monkeypatch.setitem(sys.modules, "lgpio", lgpio)
    monkeypatch.setitem(sys.modules, "evdev", FAKE_EVDEV)
    monkeypatch.setattr(app, "OledDisplay", FakeOled)
    monkeypatch.setattr(app, "is_system_shutting_down", lambda: False)
    monkeypatch.setattr(network, "ping", lambda address, timeout_s: True)
    monkeypatch.setattr(network, "get_local_ip", lambda interface: "192.168.1.20")
    FakeOled.frames = []
    return Config(
        fan=FanConfig(temperature_file=str(sensor)),
        network=NetworkConfig(vpn_check_ip="10.0.0.1"),
    )


def run_until(config, condition):
    stop = threading.Event()
    result = []
    thread = threading.Thread(target=lambda: result.append(app.run(config, stop)))
    thread.start()
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.01)
    stop.set()
    thread.join(timeout=15)
    assert not thread.is_alive()
    return result[0]


def test_service_runs_and_stops_cleanly(service, lgpio):
    exit_code = run_until(service, lambda: len(FakeOled.frames) >= 2 and lgpio.pwm)
    assert exit_code == 0
    assert FakeOled.frames == [["Starting..."], ["VPN: UP", "IP 192.168.1.20"], []]
    assert ("pwm", 27, 40.0, 50) in lgpio.calls
    assert lgpio.levels[27] == 1  # full speed after stopping
    assert FakeUInput.instances[-1].closed


def test_fan_keeps_running_without_button_support(service, lgpio, monkeypatch):
    monkeypatch.setitem(sys.modules, "evdev", None)  # makes the import fail
    assert run_until(service, lambda: lgpio.pwm) == 0
    assert ("pwm", 27, 40.0, 50) in lgpio.calls


def test_status_without_address(monkeypatch):
    monkeypatch.setattr(network, "get_local_ip", lambda interface: None)
    assert app.status_lines(NetworkConfig()) == ["VPN: not set", "eth0: no IP"]


@needs_font
@pytest.mark.parametrize(
    "lines", [["VPN: not set", "IP 255.255.255.255"], ["VPN: DOWN", "enp1s0: no IP"]]
)
@pytest.mark.parametrize("frame", range(len(display.PIXEL_SHIFTS)))
def test_text_fits_on_the_display(lines, frame):
    font = display.ImageFont.truetype(display.FONT_PATH, display.FONT_SIZE)
    shift_x, shift_y = display.PIXEL_SHIFTS[frame]
    for row, text in enumerate(lines):
        _, _, right, bottom = font.getbbox(text)
        assert shift_x + right <= display.WIDTH
        assert shift_y + row * display.LINE_HEIGHT + bottom <= display.HEIGHT


def test_command_line_reports_bad_config(tmp_path, capsys):
    path = tmp_path / "config.toml"
    path.write_text("[fan]\ngpio = 99\n")
    assert main(["--config", str(path), "check-config"]) == 2
    assert "GPIO" in capsys.readouterr().err
