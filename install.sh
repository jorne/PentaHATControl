#!/bin/bash
# Install or upgrade PentaHATControl. An existing configuration file is kept.
set -euo pipefail

readonly APP_DIR=/opt/pentahatcontrol
readonly SERVICE=pentahatcontrol.service
readonly BOOT_CONFIG=/boot/firmware/config.txt
readonly MARKER="# Added by pentahatcontrol"
readonly PACKAGES=(python3 python3-lgpio python3-evdev python3-luma.oled python3-smbus2
    fonts-dejavu-core iproute2 iputils-ping gpiod kmod)

source_dir=$(dirname "$(readlink -f "$0")")
reboot_needed=false

fail() {
    echo "error: $*" >&2
    exit 1
}

[[ $EUID -eq 0 ]] || fail "run this script with sudo"
if [[ $source_dir/ == "$APP_DIR"/* ]]; then
    fail "the project folder cannot be inside $APP_DIR, which is where it gets installed.
Move it, for example:  sudo mv $source_dir ~/PentaHATControl"
fi

# shellcheck source=/dev/null
. /etc/os-release
[[ ${VERSION_ID:-} == 26.04 ]] || echo "warning: made for Ubuntu 26.04, found ${PRETTY_NAME:-unknown}"
model=$(cat /proc/device-tree/model 2>/dev/null | tr -d '\0' || true)
[[ $model == *"Raspberry Pi 5"* ]] || echo "warning: this does not look like a Raspberry Pi 5"

systemd_running=false
[[ -d /run/systemd/system ]] && systemd_running=true

# Radxa's software uses the same pins.
if [[ -e /lib/systemd/system/rockpi-penta.service || -e /etc/systemd/system/rockpi-penta.service ]]; then
    echo "Disabling Radxa's rockpi-penta service"
    systemctl disable rockpi-penta.service
    if $systemd_running; then systemctl stop rockpi-penta.service; fi
fi

echo "Installing system packages"
apt-get update
apt-get install -y --no-install-recommends "${PACKAGES[@]}"

echo "Copying files to $APP_DIR"
if $systemd_running; then systemctl stop "$SERVICE" 2>/dev/null || true; fi
install -d -m 755 "$APP_DIR" "$APP_DIR/bin" "$APP_DIR/etc" "$APP_DIR/systemd"
rm -rf "${APP_DIR:?}/lib"
install -d -m 755 "$APP_DIR/lib" "$APP_DIR/lib/pentahatcontrol"
install -m 644 "$source_dir"/src/pentahatcontrol/*.py "$APP_DIR/lib/pentahatcontrol/"
install -m 755 "$source_dir/bin/pentahatcontrol" "$APP_DIR/bin/"
install -m 755 "$source_dir/uninstall.sh" "$APP_DIR/"
install -m 644 "$source_dir/systemd/$SERVICE" "$APP_DIR/systemd/"
if [[ -e $APP_DIR/etc/config.toml ]]; then
    install -m 644 "$source_dir/config/config.toml" "$APP_DIR/etc/config.toml.new"
    echo "Kept your configuration; the shipped defaults are in $APP_DIR/etc/config.toml.new"
else
    install -m 644 "$source_dir/config/config.toml" "$APP_DIR/etc/"
fi

"$APP_DIR/bin/pentahatcontrol" check-config || fail "fix $APP_DIR/etc/config.toml and run again"

if [[ -f $BOOT_CONFIG ]] && ! grep -Eq '^dtparam=(i2c|i2c1|i2c_arm)(=on)?[[:space:]]*$' "$BOOT_CONFIG"; then
    echo "Enabling I2C in $BOOT_CONFIG"
    # Start on a new line, also if the file does not end with one.
    [[ -z $(tail -c1 "$BOOT_CONFIG") ]] || echo >>"$BOOT_CONFIG"
    printf '%s\n[all]\ndtparam=i2c_arm=on\n' "$MARKER" >>"$BOOT_CONFIG"
    reboot_needed=true
fi

systemctl enable "$APP_DIR/systemd/$SERVICE"
if $systemd_running; then
    systemctl daemon-reload
    systemctl restart "$SERVICE"
fi

echo
echo "Installed. Set vpn_check_ip and vpn_interface in $APP_DIR/etc/config.toml, then run:"
echo "  sudo systemctl restart pentahatcontrol"
if $reboot_needed; then
    echo "Reboot to activate I2C for the display: sudo reboot"
fi
