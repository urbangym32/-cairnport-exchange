#!/bin/bash
# Real systemd test of vey-node-upgrade.py. For a throwaway CI machine only: it creates services.
# Nodes run with --offline, so nothing connects to the VEY network.
set -Eeuo pipefail
trap 'echo "FAIL at line $LINENO: $BASH_COMMAND"' ERR
cd "$(dirname "$0")"
T=$PWD/vey-node-upgrade.py
export VEY_WAIT=90 VEY_SETTLE=8
ok() { echo "PASS: $*"; }
bad() { echo "FAIL: $*"; systemctl status veylorah-node veylorah-pool-wallet-rpc --no-pager | tail -40 || true; exit 1; }
O=https://github.com/Veylorahlab/veylorah/releases/download/v0.19.1.0/veylorah-v0.19.1.0-linux-x86_64.tar.gz
curl -fsSL -o /tmp/old.tgz $O
echo "0550579a29938b5937ad63a6c8cdf3afcb4f4963cb9c790d9bfbb4392a377f33  /tmp/old.tgz" | sha256sum -c
mkdir -p /opt/old && tar xzf /tmp/old.tgz -C /opt/old --strip-components=1
for u in veynode veywallet veypool; do useradd -r -M -s /usr/sbin/nologin $u; done
install -d -o veynode -g veynode /var/lib/veylorah-node /var/lib/vey-test
install -d -o veywallet -g veywallet /var/lib/veylorah-wallet /var/log/veylorah-wallet
install -d /etc/veylorah-pool /opt/veylorah-pool/bin && echo -n pw > /etc/veylorah-pool/wallet.pass && chmod 600 /etc/veylorah-pool/wallet.pass
install -d /tmp/newwallet
/opt/old/bin/veylorah-wallet-cli --offline --generate-new-wallet /tmp/newwallet/pool --password pw --mnemonic-language English --command exit </dev/null >/tmp/cli.out 2>&1 || true
mv /tmp/newwallet/* /var/lib/veylorah-wallet/ || true
[ -s /var/lib/veylorah-wallet/pool.keys ] || { tail -3 /tmp/cli.out; bad "test wallet not made"; }
chown -R veywallet:veywallet /var/lib/veylorah-wallet
cd /etc/systemd/system
cat > veylorah-node.service <<'E'
[Unit]
Description=node
[Service]
User=veynode
ExecStart=/bin/false
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/var/lib/veylorah-node
ProtectHome=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
E
mkdir -p veylorah-node.service.d
cat > veylorah-node.service.d/zzz-cairnport-rpc.conf <<'E'
[Service]
ExecStart=
ExecStart=/opt/old/bin/veylorahd --non-interactive --offline \
  --data-dir /var/lib/veylorah-node \
  # a comment inside
  --rpc-bind-ip 127.0.0.1 --rpc-bind-port=58081 --p2p-bind-ip 127.0.0.1 \
  --rpc-restricted-bind-ip=127.0.0.1 --rpc-restricted-bind-port=58089 --no-igd --no-zmq
E
cat > vey-test.service <<'E'
[Service]
User=veynode
ExecStart=/opt/old/bin/veylorahd --testnet --non-interactive --offline --data-dir /var/lib/vey-test --p2p-bind-ip 127.0.0.1 --no-igd --no-zmq
E
cat > veylorah-pool-wallet-rpc.service <<'E'
[Service]
User=veywallet
LoadCredential=wallet.pass:/etc/veylorah-pool/wallet.pass
ExecStart=/opt/old/bin/veylorah-wallet-rpc \
  --wallet-file /var/lib/veylorah-wallet/pool \
  --password-file %d/wallet.pass \
  --daemon-address 127.0.0.1:58081 --trusted-daemon \
  --rpc-bind-ip 127.0.0.1 --rpc-bind-port 58084 --disable-rpc-login \
  --non-interactive --log-file /var/log/veylorah-wallet/wallet-rpc.log
Restart=on-failure
RestartSec=2
[Install]
WantedBy=multi-user.target
E
mkdir -p veylorah-pool-wallet-rpc.service.d
cat > veylorah-pool-wallet-rpc.service.d/10-hardening.conf <<'E'
[Service]
UMask=0077
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
ProtectProc=invisible
RestrictNamespaces=true
SystemCallArchitectures=native
SystemCallFilter=@system-service
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
ReadWritePaths=/var/lib/veylorah-wallet /var/log/veylorah-wallet
IPAddressDeny=any
IPAddressAllow=localhost
MemoryDenyWriteExecute=true
E
printf '#!/bin/sh\nexec sleep infinity\n' > /opt/veylorah-pool/bin/veylorah-pool; chmod +x /opt/veylorah-pool/bin/veylorah-pool
cat > veylorah-pool.service <<'E'
[Service]
User=veypool
ExecStart=/opt/veylorah-pool/bin/veylorah-pool --config-file /etc/veylorah-pool/pool.conf
[Install]
WantedBy=multi-user.target
E
cat > cairnport-arb1.service <<'E'
[Unit]
Requires=veylorah-node.service
After=veylorah-node.service
[Service]
ExecStart=/bin/sleep infinity
[Install]
WantedBy=multi-user.target
E
systemctl daemon-reload
systemctl enable -q veylorah-pool veylorah-pool-wallet-rpc cairnport-arb1
systemctl start veylorah-node vey-test veylorah-pool-wallet-rpc veylorah-pool cairnport-arb1
up() { for _ in $(seq 60); do curl -s -m 3 127.0.0.1:58081/get_info | grep -q '"height"' && ss -Hltn | grep -q :58084 && return; sleep 1; done; bad "services did not come up"; }
exe() { readlink /proc/$(systemctl show -p MainPID --value $1)/exe; }
all_active() { for u in veylorah-node veylorah-pool-wallet-rpc veylorah-pool cairnport-arb1 vey-test; do systemctl is-active -q $u || bad "$u is down"; done; }
up
keys=$(sha256sum < /var/lib/veylorah-wallet/pool.keys); testpid=$(systemctl show -p MainPID --value vey-test)

echo "=== check changes nothing"
python3 -I "$T" check | tee /tmp/check.out
grep -q "veylorah-node.service: veylorahd v0.19.1.0.*boot: NO.*height 1" /tmp/check.out || bad "check output"
[ ! -e /etc/systemd/system/veylorah-node.service.d/zzzz-veylorah-v0.20.0.0.conf ] && ok check

echo "=== a new version that fails is undone"
mkdir -p /opt/broken/bin && touch /opt/broken/.checked
printf '#!/bin/sh\nexit 1\n' | tee /opt/broken/bin/veylorahd > /opt/broken/bin/veylorah-wallet-rpc; chmod +x /opt/broken/bin/*
if VEY_DEST=/opt/broken VEY_STATE=/root/broken VEY_WAIT=20 python3 -I "$T" upgrade > /tmp/broken.out; then bad "broken version reported as fine"; fi
cat /tmp/broken.out; grep -q "The previous version is running again" /tmp/broken.out || bad "no undo"
up; all_active; [ "$(exe veylorah-node)" = /opt/old/libexec/veylorahd ] && ok "automatic undo"

echo "=== upgrade"
if [ "${PREINSTALLED:-0}" = 1 ]; then   # the release was already unpacked by hand
  curl -fsSL -o /tmp/new.tgz https://github.com/Veylorahlab/veylorah/releases/download/v0.20.0.0/veylorah-v0.20.0.0-linux-x86_64.tar.gz
  mkdir /opt/veylorah-v0.20.0.0 && tar xzf /tmp/new.tgz -C /opt/veylorah-v0.20.0.0 --strip-components=1
fi
python3 -I "$T" upgrade | tee /tmp/up.out
grep -q "== FINISHED OK" /tmp/up.out || bad "not finished"
all_active
for u in veylorah-node:veylorahd veylorah-pool-wallet-rpc:veylorah-wallet-rpc; do
  [ "$(exe ${u%%:*})" = /opt/veylorah-v0.20.0.0/libexec/${u##*:} ] || bad "$u not switched"; done
[ "$(exe vey-test)" = /opt/old/libexec/veylorahd ] && [ "$testpid" = "$(systemctl show -p MainPID --value vey-test)" ] || bad "test network touched"
[ "$(systemctl is-enabled veylorah-node)" = enabled ] || bad "not enabled at boot"
[ "$keys" = "$(sha256sum < /var/lib/veylorah-wallet/pool.keys)" ] || bad "wallet keys changed"
curl -s 127.0.0.1:58089/json_rpc -d '{"jsonrpc":"2.0","id":"0","method":"hard_fork_info","params":{"version":19}}' | grep -q '"earliest_height": 32410' || bad "restricted port"
ok upgrade

echo "=== crash and clean stop both come back"
systemctl kill -s KILL veylorah-node; sleep 20; up; ok "after a crash"
curl -s 127.0.0.1:58081/stop_daemon -d '{}' >/dev/null; sleep 25; up; ok "after a clean exit"
systemctl start cairnport-arb1

echo "=== a second run changes nothing"
p=$(systemctl show -p MainPID --value veylorah-node); python3 -I "$T" upgrade | tail -8
[ "$p" = "$(systemctl show -p MainPID --value veylorah-node)" ] && ok "second run"

echo "=== the port the Cairnport seed needs is put back"
sed -i 's/--rpc-restricted-bind-[a-z]*=[0-9.]*//g' /etc/systemd/system/veylorah-node.service.d/*.conf
systemctl daemon-reload; systemctl restart veylorah-node; sleep 5; up
curl -s 127.0.0.1:58089/get_info && bad "port 58089 still there" || true
echo VEY_RPC_PORT=58089 > /tmp/seed.conf
VEY_SEED_CONF=/tmp/seed.conf python3 -I "$T" upgrade | tail -14; up; all_active
curl -s 127.0.0.1:58089/get_info | grep -q '"height"' || bad "port 58089 not added"
p=$(systemctl show -p MainPID --value veylorah-node); VEY_SEED_CONF=/tmp/seed.conf python3 -I "$T" upgrade >/dev/null
[ "$p" = "$(systemctl show -p MainPID --value veylorah-node)" ] && ok "seed port, and no restart the next time"

echo "=== more connections"
hold() { python3 -c '
import socket,time,sys
s=[socket.create_connection(("127.0.0.1",58089)) for _ in range(40)]; time.sleep(12)' & sleep 3; }
hold; if curl -s -m 5 127.0.0.1:58089/get_info | grep -q height; then bad "the limit of 25 was not reached"; fi; wait || true
python3 -I "$T" more-connections | tee /tmp/more.out; grep -c "answered 30 of 30" /tmp/more.out | grep -q 2 || bad "calls failed"; all_active
hold; curl -s -m 5 127.0.0.1:58089/get_info | grep -q height || bad "still limited"; wait || true
p=$(systemctl show -p MainPID --value veylorah-node); python3 -I "$T" more-connections | grep -q "already set" || bad "second run"
[ "$p" = "$(systemctl show -p MainPID --value veylorah-node)" ] && ok "more connections"
rm /etc/systemd/system/veylorah-node.service.d/zzzzz*; systemctl daemon-reload

echo "=== undo"
python3 -I "$T" undo; up; all_active
[ "$(exe veylorah-node)" = /opt/old/libexec/veylorahd ] && [ "$(exe veylorah-pool-wallet-rpc)" = /opt/old/libexec/veylorah-wallet-rpc ] && ok undo
echo "ALL PASSED"
