from pathlib import Path

import pytest

from pentahatcontrol.config import Config, ConfigError, load_config, parse_config

SHIPPED_CONFIG = Path(__file__).parents[1] / "config" / "config.toml"


def test_shipped_config_matches_built_in_defaults():
    assert load_config(SHIPPED_CONFIG) == Config()


def test_empty_config_uses_defaults():
    assert parse_config({}) == Config()


@pytest.mark.parametrize(
    "data",
    [
        {"fna": {}},
        {"fan": 1},
        {"fan": {"speed": 1}},
        {"fan": {"gpio": "27"}},
        {"fan": {"gpio": True}},
        {"fan": {"gpio": 40}},
        {"fan": {"gpio": 17}},  # same pin as the button
        {"fan": {"steps": []}},
        {"fan": {"steps": [{"temperature_c": 50}]}},
        {"fan": {"steps": [{"temperature_c": 50, "speed_percent": 101}]}},
        {
            "fan": {
                "steps": [
                    {"temperature_c": 60, "speed_percent": 50},
                    {"temperature_c": 50, "speed_percent": 80},
                ]
            }
        },
        {"button": {"force_off_hold_s": 1}},
        {"button": {"force_off_hold_s": 60}},
        {"network": {"vpn_check_ip": "10.0.0.300"}},
        {"network": {"vpn_check_ip": "-f"}},
        {"network": {"interface": ""}},
        {"network": {"interval_s": 60}},  # plus ping time exceeds a minute
    ],
)
def test_invalid_values_are_rejected(data):
    with pytest.raises(ConfigError):
        parse_config(data)


def test_integers_are_accepted_for_float_settings():
    assert parse_config({"fan": {"interval_s": 10}}).fan.interval_s == 10


@pytest.mark.parametrize("content", [None, b"not [valid", b"\xff"])
def test_unreadable_file(tmp_path, content):
    path = tmp_path / "config.toml"
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(ConfigError):
        load_config(path)
