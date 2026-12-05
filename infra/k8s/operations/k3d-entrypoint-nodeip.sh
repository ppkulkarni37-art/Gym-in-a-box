#!/bin/sh
# Runs inside the k3d node before k3s starts (k3d runs /bin/k3d-entrypoint-*.sh).
#
# zone-ot is an internal network with no default route. k3s and flannel normally use the
# default route to find "their" IP and network interface, and fail without one. So we
# find the node's address on the zone-ot subnet and its interface, and tell k3s directly.
# Runs on every start, so it also works after a reboot or if the IP/interface changes.
set -eu
OT_PREFIX="172.30.2."

# `ip -4 -o addr` lines look like: "2: eth0    inet 172.30.2.2/24 brd ..."
LINE="$(ip -4 -o addr show | awk -v p="$OT_PREFIX" 'index($4, p) == 1 {print $2, $4; exit}')"
if [ -z "$LINE" ]; then
  echo "nodeip: no address in ${OT_PREFIX}0/24 found" >&2
  exit 1
fi
IFACE="${LINE%% *}"
IP="${LINE#* }"; IP="${IP%/*}"

mkdir -p /etc/rancher/k3s/config.yaml.d
cat > /etc/rancher/k3s/config.yaml.d/10-node-ip.yaml <<EOF
node-ip: ${IP}
flannel-iface: ${IFACE}
EOF
echo "nodeip: node-ip=${IP} flannel-iface=${IFACE}"
