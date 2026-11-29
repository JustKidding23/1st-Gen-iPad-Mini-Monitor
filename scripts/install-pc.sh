#!/bin/sh
# Installs the PC side for the current user (no sudo):
#   ~/.local/bin/ipad-monitor-host                      the program
#   ~/.local/share/applications/...host.desktop          lets KWin give it the virtual-screen protocol
#   ~/.config/autostart/io.github.justkidding23.ipadmonitor.desktop
#                                                        starts it at login; switch it off in
#                                                        System Settings -> Autostart
# Needs: usbmuxd, gstreamer (base, bad with va), json-glib, wayland; build tools: gcc, make, pkg-config.
# Run with --uninstall to remove all three.
set -eu
cd "$(dirname "$0")/.."
ID=io.github.justkidding23.ipadmonitor
BIN="$HOME/.local/bin/ipad-monitor-host"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
AUTO="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"

if [ "${1:-}" = "--uninstall" ]; then
    pkill -x ipad-monitor-ho 2>/dev/null || true
    rm -f "$BIN" "$APPS/$ID.host.desktop" "$AUTO/$ID.desktop"
    kbuildsycoca6 >/dev/null 2>&1 || true
    echo "removed"
    exit 0
fi

make -C host
mkdir -p "$(dirname "$BIN")" "$APPS" "$AUTO"
# Copy then rename, so a running copy keeps working until it restarts.
cp host/ipad-monitor-host "$BIN.new" && mv -f "$BIN.new" "$BIN"
sed "s#@EXEC@#$BIN#" host/ipad-monitor-host.desktop.in > "$APPS/$ID.host.desktop"
if [ ! -f "$AUTO/$ID.desktop" ]; then # keep the owner's on/off choice on reinstall
    cat > "$AUTO/$ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=iPad Monitor
Comment=Use the iPad as a second screen when it is plugged in
Exec=$BIN
Icon=video-display
X-KDE-autostart-phase=2
EOF
fi
kbuildsycoca6 >/dev/null 2>&1 || true
echo "installed. It starts at your next login; to start it now: setsid -f $BIN"
