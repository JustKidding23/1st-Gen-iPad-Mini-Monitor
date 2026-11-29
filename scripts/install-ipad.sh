#!/bin/sh
# Copies build/IPadMonitor.app to a jailbroken iPad over USB SSH and opens it.
# Needs: iproxy 2222:22 running, and IPAD_SSH set to an ssh command for root on the iPad
# (default: ssh -p 2222 root@127.0.0.1).
set -eu
cd "$(dirname "$0")/.."
SSH=${IPAD_SSH:-ssh -p 2222 root@127.0.0.1}
tar -C build -cf - IPadMonitor.app | $SSH 'rm -rf /Applications/IPadMonitor.app && tar -C /Applications -xf - &&
  chown -R root:wheel /Applications/IPadMonitor.app && chmod 755 /Applications/IPadMonitor.app/IPadMonitor &&
  cd / && su mobile -c uicache && uiopen ipadmonitor://'
echo "installed and opened"
