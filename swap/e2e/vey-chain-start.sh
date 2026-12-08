#!/usr/bin/env bash
# Isolated VEY FCMP++ QA testnet (offline, fixed difficulty 1). Test coins only.
B=/home/claude/swap/vey-src/build/qa/bin; cd /home/claude/swap/rt
$B/veylorahd --testnet --offline --fixed-difficulty 1 --data-dir node --rpc-bind-ip 127.0.0.1 --rpc-bind-port 48081 --p2p-bind-ip 127.0.0.1 --p2p-bind-port 48080 --no-igd --no-zmq --non-interactive --disable-dns-checkpoints --rpc-max-connections-per-private-ip 400 --rpc-max-connections 800 --detach --log-file $PWD/node.log
sleep 5
nohup $B/veylorah-wallet-rpc --testnet --daemon-address 127.0.0.1:48081 --rpc-bind-port 48090 --disable-rpc-login --wallet-dir $PWD/w --log-file $PWD/wrpc.log > wrpc.out 2>&1 &
sleep 4
