import pytest

from pentahatcontrol.config import FanConfig
from pentahatcontrol.fan import Fan, FanCurve
from pentahatcontrol.gpio import GpioChip, GpioError


@pytest.mark.parametrize(
    ("temperature", "speed"),
    [(20, 0), (44.9, 0), (45, 25), (55, 50), (65, 75), (70, 100), (95, 100)],
)
def test_steps(temperature, speed):
    assert FanCurve(FanConfig().steps, 3).update(temperature) == speed


def test_hysteresis_delays_slowing_down():
    curve = FanCurve(FanConfig().steps, 3)
    temperatures = [56, 54, 52, 51.9, 43, 42, 41.9]
    assert [curve.update(t) for t in temperatures] == [50, 50, 50, 25, 25, 25, 0]


def make_fan(lgpio, tmp_path, reading):
    sensor = tmp_path / "temp"
    if reading is not None:
        sensor.write_text(f"{reading}\n")
    return Fan(GpioChip(lgpio), FanConfig(temperature_file=str(sensor)))


def test_fan_starts_at_full_speed(lgpio, tmp_path):
    make_fan(lgpio, tmp_path, 40000)
    assert lgpio.levels[27] == 1


def test_update_sets_pwm_only_on_change(lgpio, tmp_path):
    fan = make_fan(lgpio, tmp_path, 56000)
    fan.update()
    fan.update()
    assert [call for call in lgpio.calls if call[0] == "pwm"] == [("pwm", 27, 40.0, 50)]


@pytest.mark.parametrize("reading", [None, "garbage"])
def test_full_speed_when_temperature_is_unreadable(lgpio, tmp_path, reading):
    fan = make_fan(lgpio, tmp_path, reading)
    fan.update()
    assert lgpio.pwm[27] == (40.0, 100)


@pytest.mark.parametrize(("shutting_down", "level"), [(True, 0), (False, 1)])
def test_stop_leaves_a_steady_level(lgpio, tmp_path, shutting_down, level):
    fan = make_fan(lgpio, tmp_path, 56000)
    fan.update()
    fan.stop(system_is_shutting_down=shutting_down)
    assert lgpio.calls[-2:] == [("pwm", 27, 0, 0), ("write", 27, level)]


def test_header_chip_is_found_by_label(lgpio, monkeypatch):
    lgpio.labels = ("gpio-brcmstb", "pinctrl-rp1")
    monkeypatch.setattr("glob.glob", lambda _: ["/dev/gpiochip1", "/dev/gpiochip0"])
    GpioChip(lgpio)
    assert lgpio.calls == [("close", 0)]


def test_missing_header_chip(lgpio):
    lgpio.labels = ("something-else",)
    with pytest.raises(GpioError):
        GpioChip(lgpio)
