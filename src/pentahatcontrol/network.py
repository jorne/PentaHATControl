"""VPN reachability and local IP address."""

from __future__ import annotations

import json
import logging
import subprocess
from enum import Enum

from pentahatcontrol.config import NetworkConfig

log = logging.getLogger(__name__)


class VpnStatus(Enum):
    UP = "UP"
    DOWN = "DOWN"
    NOT_CONFIGURED = "not set"


def check_vpn(config: NetworkConfig) -> VpnStatus:
    """The VPN is up if any of the ping attempts gets a reply."""
    if not config.vpn_check_ip:
        return VpnStatus.NOT_CONFIGURED
    for _ in range(config.ping_attempts):
        if ping(config.vpn_check_ip, config.ping_timeout_s, config.vpn_interface):
            return VpnStatus.UP
    return VpnStatus.DOWN


def ping(address: str, timeout_s: int, interface: str = "") -> bool:
    """Ping once. With an interface, the request and reply must pass through it."""
    command = ["ping", "-n", "-q", "-c", "1", "-W", str(timeout_s)]
    if interface:
        command += ["-I", interface]
    command.append(address)
    try:
        result = subprocess.run(command, capture_output=True, timeout=timeout_s + 1, check=False)
    except subprocess.TimeoutExpired:
        return False
    except OSError as error:
        log.error("cannot run ping: %s", error)
        return False
    return result.returncode == 0


def get_local_ip(interface: str) -> str | None:
    """Return the first global IPv4 address of the interface, if it has one."""
    command = ["ip", "-json", "-4", "address", "show", "dev", interface]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_ip_output(result.stdout)


def parse_ip_output(output: str) -> str | None:
    try:
        links = json.loads(output)
    except json.JSONDecodeError:
        return None
    for link in links:
        for address in link.get("addr_info", []):
            if address.get("family") == "inet" and address.get("scope") == "global":
                return str(address["local"])
    return None
