"""Loading and validation of the TOML configuration file."""

from __future__ import annotations

import ipaddress
import itertools
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path("/opt/pentahatcontrol/etc/config.toml")

# Status information must be refreshed at least this often.
MAX_STATUS_PERIOD_S = 60
# Must stay well below TimeoutStopSec in the systemd unit.
MAX_FORCE_OFF_HOLD_S = 20


class ConfigError(ValueError):
    """The configuration file is missing, unreadable or contains invalid values."""


@dataclass(frozen=True)
class FanStep:
    temperature_c: float
    speed_percent: float


@dataclass(frozen=True)
class FanConfig:
    gpio: int = 27
    pwm_frequency_hz: float = 40.0
    interval_s: float = 5.0
    hysteresis_c: float = 3.0
    temperature_file: str = "/sys/class/thermal/thermal_zone0/temp"
    steps: tuple[FanStep, ...] = (
        FanStep(45, 25),
        FanStep(55, 50),
        FanStep(65, 75),
        FanStep(70, 100),
    )


@dataclass(frozen=True)
class ButtonConfig:
    gpio: int = 17
    force_off_hold_s: float = 8.0


@dataclass(frozen=True)
class DisplayConfig:
    i2c_bus: int = 1
    i2c_address: int = 0x3C
    reset_gpio: int = 23
    rotate: bool = False


@dataclass(frozen=True)
class NetworkConfig:
    vpn_check_ip: str = ""
    interface: str = "eth0"
    interval_s: float = 30.0
    ping_attempts: int = 3
    ping_timeout_s: int = 2


@dataclass(frozen=True)
class Config:
    fan: FanConfig = FanConfig()
    button: ButtonConfig = ButtonConfig()
    display: DisplayConfig = DisplayConfig()
    network: NetworkConfig = NetworkConfig()


def load_config(path: Path) -> Config:
    """Read the configuration file. Omitted settings keep their default value."""
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"cannot read {path}: {error}") from error
    return parse_config(data)


def parse_config(data: dict[str, Any]) -> Config:
    unknown = set(data) - {"fan", "button", "display", "network"}
    if unknown:
        raise ConfigError(f"unknown section(s): {', '.join(sorted(unknown))}")

    fan = dict(_section(data, "fan"))
    if "steps" in fan:
        fan["steps"] = _parse_steps(fan["steps"])

    config = Config(
        fan=_build(FanConfig, "fan", fan),
        button=_build(ButtonConfig, "button", _section(data, "button")),
        display=_build(DisplayConfig, "display", _section(data, "display")),
        network=_build(NetworkConfig, "network", _section(data, "network")),
    )
    _validate(config)
    return config


def _section(data: dict[str, Any], name: str) -> dict[str, Any]:
    section = data.get(name, {})
    if not isinstance(section, dict):
        raise ConfigError(f"[{name}] must be a table")
    return section


def _build[T](cls: type[T], section: str, values: dict[str, Any]) -> T:
    """Create a config dataclass, rejecting unknown keys and wrong value types."""
    defaults = cls()
    known = {field.name for field in fields(cls)}  # type: ignore[arg-type]
    for key, value in values.items():
        if key not in known:
            raise ConfigError(f"unknown setting [{section}] {key}")
        expected = type(getattr(defaults, key))
        accepted = (int, float) if expected is float else (expected,)
        # bool is a subclass of int, so it has to be rejected explicitly.
        if not isinstance(value, accepted) or (isinstance(value, bool) and expected is not bool):
            raise ConfigError(f"[{section}] {key} must be of type {expected.__name__}")
    return cls(**values)


def _parse_steps(raw: Any) -> tuple[FanStep, ...]:
    if not isinstance(raw, list) or not raw:
        raise ConfigError("[fan] steps must be a non-empty list")
    steps = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"temperature_c", "speed_percent"}:
            raise ConfigError("each fan step needs exactly temperature_c and speed_percent")
        if not all(type(value) in (int, float) for value in item.values()):
            raise ConfigError("fan step values must be numbers")
        steps.append(FanStep(**item))
    return tuple(steps)


def _validate(config: Config) -> None:
    fan, button, display, network = config.fan, config.button, config.display, config.network

    temperatures = [step.temperature_c for step in fan.steps]
    speeds = [step.speed_percent for step in fan.steps]
    _require(
        all(low < high for low, high in itertools.pairwise(temperatures)),
        "[fan] step temperatures must be in ascending order",
    )
    _require(speeds == sorted(speeds), "[fan] step speeds must not decrease")
    _require(all(0 <= speed <= 100 for speed in speeds), "[fan] speed_percent must be 0-100")
    _require(0 <= fan.hysteresis_c <= 20, "[fan] hysteresis_c must be 0-20")
    _require(1 <= fan.interval_s <= MAX_STATUS_PERIOD_S, "[fan] interval_s must be 1-60")
    _require(0.1 <= fan.pwm_frequency_hz <= 10_000, "[fan] pwm_frequency_hz must be 0.1-10000")

    pins = [fan.gpio, button.gpio, display.reset_gpio]
    _require(all(0 <= pin <= 27 for pin in pins), "GPIO numbers must be 0-27")
    _require(len(set(pins)) == len(pins), "fan, button and display reset need different GPIOs")

    hold = button.force_off_hold_s
    _require(
        hold == 0 or 3 <= hold <= MAX_FORCE_OFF_HOLD_S,
        "[button] force_off_hold_s must be 0 (disabled) or 3-20",
    )
    _require(0x03 <= display.i2c_address <= 0x77, "[display] i2c_address is out of range")

    if network.vpn_check_ip:
        try:
            ipaddress.ip_address(network.vpn_check_ip)
        except ValueError as error:
            raise ConfigError(f"[network] vpn_check_ip: {error}") from error
    _require(
        bool(network.interface) and not network.interface.startswith("-"),
        "[network] interface must be an interface name such as eth0",
    )
    _require(network.ping_attempts >= 1, "[network] ping_attempts must be at least 1")
    _require(network.ping_timeout_s >= 1, "[network] ping_timeout_s must be at least 1")
    _require(network.interval_s >= 5, "[network] interval_s must be at least 5")
    # ping() allows one second more than the ping timeout before it gives up.
    worst_case = network.interval_s + network.ping_attempts * (network.ping_timeout_s + 1)
    _require(
        worst_case <= MAX_STATUS_PERIOD_S,
        "[network] interval_s + ping_attempts * (ping_timeout_s + 1) must not exceed 60",
    )


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ConfigError(message)
