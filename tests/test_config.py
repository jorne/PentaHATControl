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
        {"button": 1},
        {"button": {"speed": 1}},
        {"button": {"gpio": "17"}},
        {"button": {"gpio": True}},
        {"button": {"gpio": 40}},
        {"button": {"gpio": 23}},  # same pin as the display reset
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
    assert parse_config({"network": {"interval_s": 10}}).network.interval_s == 10


def test_fan_section_of_older_versions_is_ignored():
    assert parse_config({"fan": {"gpio": 27, "steps": []}}) == Config()


@pytest.mark.parametrize("content", [None, b"not [valid", b"\xff"])
def test_unreadable_file(tmp_path, content):
    path = tmp_path / "config.toml"
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(ConfigError):
        load_config(path)
