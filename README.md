# PentaHATControl

Controls the top board of the Radxa Penta SATA HAT on a Raspberry Pi 5 running
Ubuntu 26.04 LTS.

- **Button:** works like the Pi 5 power button (see the limits below).
- **OLED:** shows the VPN status and the local IP address.

## About this project

This app was made for one specific use case: a Raspberry Pi 5 NAS running Ubuntu Server,
with a WireGuard tunnel. You are welcome to use it and to suggest improvements, but it is
not going to become an all-purpose app.

**The HAT fan is not controlled.** The fan in this build has no control input. If you need
fan control, this app does not provide it.

**Made with AI.** The code, tests and documentation were written by an AI (Claude, by
Anthropic). It has been tried on a single hardware setup, so check for yourself that it
suits yours before you rely on it.

Released under the [MIT License](LICENSE).

## Install

Copy or clone this folder to the Pi, for example into your home folder (not into
`/opt/pentahatcontrol`, where the installer puts the application). Then run on the Pi:

```sh
cd PentaHATControl
sudo ./install.sh
sudo nano /opt/pentahatcontrol/etc/config.toml    # set vpn_check_ip and vpn_interface
sudo systemctl restart pentahatcontrol
```

The installer copies `config/config.toml` from this folder to
`/opt/pentahatcontrol/etc/config.toml`. The service reads only the installed copy, so make your
changes there.

If the installer says so, reboot once to activate I2C. The service starts on every boot.
To upgrade, run `sudo ./install.sh` again. Your configuration is kept.

## Checking the hardware

Confirmed to work on the setup above: the button shutting down the Pi, the display, the VPN
status and starting on boot. Forcing the power off with a long hold has only been tested with
simulated hardware.

To check another build, or to find a fault, stop the service and run the test commands:

```sh
sudo systemctl stop pentahatcontrol
alias penta='sudo /opt/pentahatcontrol/bin/pentahatcontrol'
penta test-button     # reports presses and long holds; nothing shuts down
penta test-display    # shows two test lines for 10 seconds
sudo systemctl start pentahatcontrol
```

If something fails, send the output of `penta diagnose`.

## Configuration

All settings are in `/opt/pentahatcontrol/etc/config.toml`, with an explanation per setting.
After a change:

```sh
sudo /opt/pentahatcontrol/bin/pentahatcontrol check-config
sudo systemctl restart pentahatcontrol
```

An invalid file is rejected with a message, and the service will not start until it is fixed.

## Behaviour

**Button.** Press and release are passed to Ubuntu as a real power key, so the
`HandlePowerKey` settings of `systemd-logind` apply. Ubuntu Server shuts down on a press.
Differences with the onboard button:

- It cannot start a Pi that is shut down.
- Holding it for 8 seconds forces the power off, but this is done in software and does not
  work if the system is frozen. It does not shut down cleanly, which is a risk for data on the
  drives. Set `force_off_hold_s = 0` to disable it.

**VPN status.** `UP` means `vpn_check_ip` answered one of three pings. It is checked every
30 seconds. Set `vpn_interface` to the tunnel's interface (for WireGuard usually `wg0`) to
send the pings through the tunnel only. Without it, any device that answers on that address
counts, also outside the VPN.

**Display.** The display on this HAT rejects long I2C transfers, so the image is sent in
blocks of 32 bytes.

**Failures.** A display problem does not stop the button from working, and the other way
round. The service restarts itself after a crash.

## Logs

```sh
systemctl status pentahatcontrol
journalctl -u pentahatcontrol -f
```

## What is changed outside /opt/pentahatcontrol

- Two links in `/etc/systemd/system`, to start the service on boot.
- If I2C was off: three lines in `/boot/firmware/config.txt`.
- System packages: `python3-lgpio`, `python3-evdev`, `python3-luma.oled`, `python3-smbus2`,
  `fonts-dejavu-core`, `iproute2`, `iputils-ping`, `gpiod`, `kmod`.
- Radxa's `rockpi-penta` service is disabled if it is present.

`sudo /opt/pentahatcontrol/uninstall.sh` removes the application, its configuration, the
links and the added lines. Packages stay installed, and Radxa's service stays disabled.

## Development

```sh
python3 -m pytest      # no Pi needed
ruff check . && ruff format --check . && mypy src
```

| Module | Responsibility |
|--------|----------------|
| `config.py` | Loading and validating settings |
| `gpio.py` | Access to the header pins |
| `button.py` | Debouncing, power key, forced power off |
| `network.py` | Ping and local IP address |
| `display.py` | Drawing on the OLED |
| `app.py` | Threads, startup and shutdown |
| `tools.py` | Diagnostic and test commands |

The pin numbers come from Radxa's own
[Raspberry Pi 5 settings](https://github.com/radxa/rockpi-penta): button
GPIO17, display reset GPIO23, display at I2C address 0x3C.
