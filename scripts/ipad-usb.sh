#!/bin/sh
# Runs a command (e.g. scripts/install-ipad.sh) with SSH to a jailbroken iPad over the USB cable.
# Starts iproxy (USB port 22 -> localhost:2222) if it isn't running, sets IPAD_SSH with the options iOS 9's old
# OpenSSH needs, and shares one SSH connection so the iPad's root password is asked for only once.
# Extra ssh options (e.g. a key) can be given in IPAD_SSH_OPTS.
set -eu
started=""
if ! (exec 3<>/dev/tcp/127.0.0.1/2222) 2>/dev/null; then
    iproxy 2222:22 >/dev/null 2>&1 &
    started=$!
    sleep 1
fi
ctl="${XDG_RUNTIME_DIR:-/tmp}/ipad-monitor-ssh-%r@%h:%p"
IPAD_SSH="ssh -p 2222 -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa \
-o KexAlgorithms=+diffie-hellman-group14-sha1 -o Ciphers=+aes128-cbc -o MACs=+hmac-sha1 \
-o StrictHostKeyChecking=accept-new -o ControlMaster=auto -o ControlPath=$ctl -o ControlPersist=60 \
${IPAD_SSH_OPTS:-} root@127.0.0.1"
export IPAD_SSH
echo "Connecting to the iPad over USB (it may ask for the iPad's root password once)"
$IPAD_SSH true
status=0
"$@" || status=$?
$IPAD_SSH -O exit 2>/dev/null || true
[ -n "$started" ] && kill "$started" 2>/dev/null
exit $status
