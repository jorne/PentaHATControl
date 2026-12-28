import subprocess

import pytest

from pentahatcontrol import network
from pentahatcontrol.config import NetworkConfig
from pentahatcontrol.network import VpnStatus

IP_OUTPUT = """[{"ifname": "eth0", "addr_info": [
    {"family": "inet", "local": "169.254.1.2", "scope": "link"},
    {"family": "inet", "local": "192.168.1.20", "scope": "global"}]}]"""


def test_parse_ip_output_skips_link_local():
    assert network.parse_ip_output(IP_OUTPUT) == "192.168.1.20"


@pytest.mark.parametrize("output", ["", "[]", "[{}]", "nonsense"])
def test_parse_ip_output_without_address(output):
    assert network.parse_ip_output(output) is None


def test_missing_interface_has_no_address():
    assert network.get_local_ip("does-not-exist0") is None


@pytest.mark.parametrize(
    ("replies", "status", "attempts"),
    [
        ([True], VpnStatus.UP, 1),
        ([False, False, True], VpnStatus.UP, 3),
        ([False, False, False], VpnStatus.DOWN, 3),
    ],
)
def test_vpn_status(monkeypatch, replies, status, attempts):
    calls = []

    def fake_ping(address, timeout_s, interface):
        calls.append(address)
        return replies[len(calls) - 1]

    monkeypatch.setattr(network, "ping", fake_ping)
    assert network.check_vpn(NetworkConfig(vpn_check_ip="10.0.0.1")) is status
    assert len(calls) == attempts


def test_vpn_not_configured():
    assert network.check_vpn(NetworkConfig()) is VpnStatus.NOT_CONFIGURED


@pytest.mark.parametrize("error", [subprocess.TimeoutExpired("ping", 1), FileNotFoundError()])
def test_ping_errors_count_as_failure(monkeypatch, error):
    def raise_error(*args, **kwargs):
        raise error

    monkeypatch.setattr(subprocess, "run", raise_error)
    assert network.ping("10.0.0.1", 1) is False


@pytest.mark.parametrize(("interface", "extra"), [("", []), ("wg0", ["-I", "wg0"])])
def test_ping_uses_the_vpn_interface(monkeypatch, interface, extra):
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    config = NetworkConfig(vpn_check_ip="10.0.0.1", vpn_interface=interface)
    assert network.check_vpn(config) is VpnStatus.UP
    assert commands == [["ping", "-n", "-q", "-c", "1", "-W", "2", *extra, "10.0.0.1"]]
