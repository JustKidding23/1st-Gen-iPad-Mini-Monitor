#!/bin/sh
# Keeps the IPad Monitor app on screen. launchd runs this every 3 seconds.
# The app writes /var/mobile/Library/IPadMonitor/state:
#   "background"        it was sent to the background (Home pressed): bring it back
#   "paused <boot time>" "Close app" was chosen: leave it closed until the iPad restarts
S=/var/mobile/Library/IPadMonitor/state
state=$(cat "$S" 2>/dev/null)
case "$state" in
paused*)
    boot=$(sysctl -n kern.boottime | sed 's/^{ sec = \([0-9]*\),.*/\1/')
    [ "${state#paused }" = "$boot" ] && exit 0
    rm -f "$S" # the iPad restarted since: look after the app again
    state= ;;
esac
ps ax -o comm | grep -q '/SpringBoard.app/SpringBoard$' || exit 0 # still booting
if [ "$state" != background ] && ps ax -o comm | grep -q '/IPadMonitor.app/IPadMonitor$'; then
    exit 0 # running and on screen
fi
exec /usr/bin/uiopen ipadmonitor://
