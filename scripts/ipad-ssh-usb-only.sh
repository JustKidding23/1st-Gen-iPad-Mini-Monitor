#!/bin/sh
# Makes the iPad's SSH server reachable only over the USB cable (not Wi-Fi): launchd listens on 127.0.0.1, which
# is where usbmuxd connections arrive. Password login over USB keeps working.
# Safety switch: the change is undone automatically after 2 minutes unless a fresh USB login works.
# Run with ssh access set up, e.g.: scripts/ipad-usb.sh scripts/ipad-ssh-usb-only.sh
set -eu
SSH=${IPAD_SSH:-ssh -p 2222 root@127.0.0.1}
$SSH 'P=/Library/LaunchDaemons/com.openssh.sshd.plist
grep -q SockNodeName $P && { echo "already USB-only"; exit 0; }
cp $P /var/root/com.openssh.sshd.plist.backup; rm -f /var/root/ssh-ok /var/root/ssh-switch.log
sed "s#<key>SockServiceName</key>#<key>SockNodeName</key>\n            <string>127.0.0.1</string>\n            <key>SockServiceName</key>#" /var/root/com.openssh.sshd.plist.backup > /var/root/com.openssh.sshd.plist.new
cat > /var/root/ssh-switch.sh <<EOF
#!/bin/sh
trap "" HUP
P=$P
sleep 2
cp /var/root/com.openssh.sshd.plist.new \$P; chown root:wheel \$P; chmod 644 \$P
launchctl unload \$P; launchctl load \$P
sleep 120
if [ ! -f /var/root/ssh-ok ]; then
  cp /var/root/com.openssh.sshd.plist.backup \$P; launchctl unload \$P; launchctl load \$P; echo rolled-back > /var/root/ssh-switch.log
else
  echo kept > /var/root/ssh-switch.log
fi
EOF
(sh /var/root/ssh-switch.sh </dev/null >/dev/null 2>&1 &)'
sleep 12
for i in 1 2 3 4; do
    if $SSH 'grep -q SockNodeName /Library/LaunchDaemons/com.openssh.sshd.plist && touch /var/root/ssh-ok'; then
        echo "done: the iPad's SSH now only answers over USB"
        exit 0
    fi
    sleep 5
done
echo "couldn't log in again over USB: the change will be undone automatically within 2 minutes" >&2
exit 1
