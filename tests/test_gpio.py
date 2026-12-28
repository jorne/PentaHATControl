import pytest

from pentahatcontrol.gpio import GpioChip, GpioError


def test_header_chip_is_found_by_label(lgpio, monkeypatch):
    lgpio.labels = ("gpio-brcmstb", "pinctrl-rp1")
    monkeypatch.setattr("glob.glob", lambda _: ["/dev/gpiochip1", "/dev/gpiochip0"])
    GpioChip(lgpio)
    assert lgpio.calls == [("close", 0)]


def test_missing_header_chip(lgpio):
    lgpio.labels = ("something-else",)
    with pytest.raises(GpioError):
        GpioChip(lgpio)
