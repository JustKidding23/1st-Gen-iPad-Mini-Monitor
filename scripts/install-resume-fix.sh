#!/bin/sh
# Installs the after-sleep hook that restarts usbmuxd when the PC wakes (system/ipad-monitor-resume), so the iPad
# reconnects by itself after sleep. Needs root: sudo scripts/install-resume-fix.sh   (--uninstall to remove)
set -eu
cd "$(dirname "$0")/.."
DEST=/usr/lib/systemd/system-sleep/ipad-monitor-resume
if [ "${1:-}" = "--uninstall" ]; then
    rm -f "$DEST"
    echo "removed $DEST"
    exit 0
fi
install -m 755 system/ipad-monitor-resume "$DEST"
echo "installed $DEST"
systemctl restart usbmuxd.service && echo "restarted usbmuxd (the iPad should reconnect now)"
