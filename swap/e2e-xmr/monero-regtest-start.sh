#!/usr/bin/env bash
# Isolated Monero regtest (official v0.18.4.6 build, offline, fixed difficulty 1). Test coins only.
B=/home/claude/swap/xmr/monero-src/build/rel/bin; cd /home/claude/swap/xmr/rt
$B/monerod --regtest --keep-fakechain --offline --fixed-difficulty 1 --data-dir node --rpc-bind-ip 127.0.0.1 --rpc-bind-port 58081 --p2p-bind-ip 127.0.0.1 --p2p-bind-port 58080 --no-igd --no-zmq --non-interactive --disable-dns-checkpoints --rpc-max-connections-per-private-ip 400 --rpc-max-connections 800 --detach --log-file $PWD/node.log
sleep 5
# helper wallet-rpc for the test harness only (receiver/miner wallets), loopback, no login
nohup $B/monero-wallet-rpc --daemon-address 127.0.0.1:58081 --rpc-bind-ip 127.0.0.1 --rpc-bind-port 58090 --allow-mismatched-daemon-version --disable-rpc-login --wallet-dir $PWD/w --log-file $PWD/wrpc.log > wrpc.out 2>&1 &
sleep 4
