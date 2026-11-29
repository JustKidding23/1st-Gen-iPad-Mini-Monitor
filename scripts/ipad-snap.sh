#!/bin/sh
# Saves a picture of the iPad app's screen to the given file (debug; see checkSnapshotRequest in main.m).
# Optional second argument: JSON for a test scene rendered off screen, e.g.
#   '{"size":[768,1024],"scene":{"count":3,"layout":0}}'
# (clockType in the JSON is saved as the app's clock type).
set -eu
SSH=${IPAD_SSH:-ssh -p 2222 root@127.0.0.1}
OUT=${1:-snap.png}
printf '%s' "${2:-}" | $SSH 'mkdir -p /var/mobile/Library/IPadMonitor && rm -f /var/mobile/Library/IPadMonitor/snap.png &&
  cat > /var/mobile/Library/IPadMonitor/snap-request && chown -R mobile /var/mobile/Library/IPadMonitor &&
  for i in 1 2 3 4 5 6; do sleep 1; [ -f /var/mobile/Library/IPadMonitor/snap.png ] && break; done &&
  cat /var/mobile/Library/IPadMonitor/snap.png' > "$OUT"
echo "saved $OUT"
