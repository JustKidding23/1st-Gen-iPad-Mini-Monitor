#!/bin/sh
# Copies build/IPadMonitor.app to a jailbroken iPad over USB SSH, opens it, and installs the keeper
# (a launchd job that reopens the app after a reboot or crash).
# Needs: iproxy 2222:22 running, and IPAD_SSH set to an ssh command for root on the iPad
# (default: ssh -p 2222 root@127.0.0.1).
set -eu
cd "$(dirname "$0")/.."
SSH=${IPAD_SSH:-ssh -p 2222 root@127.0.0.1}
[ -x build/IPadMonitor.app/IPadMonitor ] || { echo "build/IPadMonitor.app is missing: run scripts/build-ios.sh" >&2; exit 1; }
tar -C build -cf - IPadMonitor.app | $SSH 'rm -rf /tmp/ipm-new && mkdir /tmp/ipm-new && tar -C /tmp/ipm-new -xf - &&
  [ -x /tmp/ipm-new/IPadMonitor.app/IPadMonitor ] && rm -rf /Applications/IPadMonitor.app &&
  mv /tmp/ipm-new/IPadMonitor.app /Applications/ &&
  chown -R root:wheel /Applications/IPadMonitor.app && chmod 755 /Applications/IPadMonitor.app/IPadMonitor &&
  cd / && su mobile -c uicache && (killall IPadMonitor 2>/dev/null; sleep 1; uiopen ipadmonitor://)'
# The keeper reopens the app after a reboot or crash.
K=io.github.justkidding23.ipadmonitor.keeper
$SSH "cat > /usr/libexec/ipadmonitor-keeper.sh && chmod 755 /usr/libexec/ipadmonitor-keeper.sh" < ios/keeper/ipadmonitor-keeper.sh
$SSH "cat > /Library/LaunchDaemons/$K.plist && chown root:wheel /Library/LaunchDaemons/$K.plist &&
  chmod 644 /Library/LaunchDaemons/$K.plist && (launchctl unload /Library/LaunchDaemons/$K.plist 2>/dev/null; true) &&
  launchctl load /Library/LaunchDaemons/$K.plist" < ios/keeper/$K.plist
echo "installed and opened"
