#!/bin/sh
# Opens the IPad Monitor app whenever it is not running (after a reboot, a crash, or being closed).
# launchd runs this every 10 seconds (io.github.justkidding23.ipadmonitor.keeper.plist).
ps ax -o comm | grep -q '/IPadMonitor.app/IPadMonitor$' && exit 0
ps ax -o comm | grep -q '/SpringBoard.app/SpringBoard$' || exit 0 # still booting
exec /usr/bin/uiopen ipadmonitor://
