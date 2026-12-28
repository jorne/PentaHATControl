# PentaHATControl

Controls the top board of the Radxa Penta SATA HAT on a Raspberry Pi 5 running
Ubuntu 26.04 LTS.

- **Fan:** speed follows the processor temperature, in configurable steps.
- **Button:** works like the Pi 5 power button (see the limits below).
- **OLED:** shows the VPN status and the local IP address.

## Install

Copy or clone this folder to the Pi, for example into your home folder (not into
`/opt/pentahatcontrol`, where the installer puts the application). Then run on the Pi:

```sh
cd PentaHATControl
sudo ./install.sh
sudo nano /opt/pentahatcontrol/etc/config.toml    # set vpn_check_ip
sudo systemctl restart pentahatcontrol
```

The installer copies `config/config.toml` from this folder to
`/opt/pentahatcontrol/etc/config.toml`. The service reads only the installed copy, so make your
changes there.

If the installer says so, reboot once to activate I2C. The service starts on every boot.
To upgrade, run `sudo ./install.sh` again. Your configuration is kept.

## Hardware test

The software has been tested with simulated GPIO, button and display hardware. Please check
these on the real HAT. Stop the service first:

```sh
sudo systemctl stop pentahatcontrol
alias penta='sudo /opt/pentahatcontrol/bin/pentahatcontrol'
```

| # | Do | Expected |
|---|----|----------|
| 1 | `penta test-fan` | Fan runs at 100, 75, 50, 25 and 0%, 8 seconds each. Note any speed where it stalls, whines or does not change. |
| 2 | `penta test-button`, press a few times, then hold 10 s | `press` and `release` for each push, `long hold detected` after 8 s. Nothing shuts down. |
| 3 | `penta test-display` | Two readable lines, the right way up. |

Then start the service with `sudo systemctl start pentahatcontrol`:

| # | Do | Expected |
|---|----|----------|
| 4 | Look at the display | `VPN: UP` and the Pi's address. |
| 5 | Disconnect the VPN, wait one minute | `VPN: DOWN`. Reconnect: `VPN: UP` within a minute. |
| 6 | `sudo reboot` | Display and fan work again without logging in. |
| 7 | Press the HAT button briefly | Clean shutdown. Display goes blank and the fan stops. |

Test 7 powers the Pi down. Start it again with the onboard button or by reconnecting power.

If something fails, send the output of `penta diagnose`.

## Configuration

All settings are in `/opt/pentahatcontrol/etc/config.toml`, with an explanation per setting.
After a change:

```sh
sudo /opt/pentahatcontrol/bin/pentahatcontrol check-config
sudo systemctl restart pentahatcontrol
```

An invalid file is rejected with a message, and the service will not start until it is fixed.

| Temperature | Default fan speed |
|-------------|-------------------|
| below 45 °C | off |
| from 45 °C | 25% |
| from 55 °C | 50% |
| from 65 °C | 75% |
| from 70 °C | 100% |

The fan slows down only once the temperature is 3 °C below a step.

## Behaviour

**Button.** Press and release are passed to Ubuntu as a real power key, so the
`HandlePowerKey` settings of `systemd-logind` apply. Ubuntu Server shuts down on a press.
Differences with the onboard button:

- It cannot start a Pi that is shut down.
- Holding it for 8 seconds forces the power off, but this is done in software and does not
  work if the system is frozen.

**VPN status.** `UP` means `vpn_check_ip` answered one of three pings. Use an address that
is only reachable through the tunnel. It is checked every 30 seconds.

**Failures.** The fan runs at full speed if the temperature cannot be read, and is left at
full speed if the service stops while the Pi stays on. A missing display or button does not
stop fan control. The service restarts itself after a crash.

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
| `fan.py` | Fan curve and software PWM |
| `button.py` | Debouncing, power key, forced power off |
| `network.py` | Ping and local IP address |
| `display.py` | Drawing on the OLED |
| `app.py` | Threads, startup and shutdown |
| `tools.py` | Diagnostic and test commands |

The pin numbers come from Radxa's own
[Raspberry Pi 5 settings](https://github.com/radxa/rockpi-penta): fan GPIO27, button
GPIO17, display reset GPIO23, display at I2C address 0x3C.
