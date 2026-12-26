#!/bin/bash
# Remove PentaHATControl, including its configuration. System packages are left installed.
set -euo pipefail

readonly APP_DIR=/opt/pentahatcontrol
readonly SERVICE=pentahatcontrol.service
readonly BOOT_CONFIG=/boot/firmware/config.txt
readonly MARKER="# Added by pentahatcontrol"

[[ $EUID -eq 0 ]] || {
    echo "error: run this script with sudo" >&2
    exit 1
}

if [[ -d /run/systemd/system ]]; then
    systemctl stop "$SERVICE" 2>/dev/null || true
fi
systemctl disable "$SERVICE" 2>/dev/null || true

if [[ -f $BOOT_CONFIG ]]; then
    # Remove the marker and the two lines the installer wrote after it.
    sed -i "/^$MARKER\$/,+2d" "$BOOT_CONFIG"
fi

rm -rf "${APP_DIR:?}"
if [[ -d /run/systemd/system ]]; then
    systemctl daemon-reload
fi
echo "PentaHATControl removed."
