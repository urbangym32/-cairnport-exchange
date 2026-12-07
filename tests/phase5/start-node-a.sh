#!/usr/bin/env bash
# Phase 5 isolated FCMP++ node A (loopback, exclusive peer node B). Many local wallet processes share 127.0.0.1, so the
# per-IP RPC connection limit (default 25 for private IPs) is raised; Phase 4 ran each process on its own container IP.
B=/home/claude/veylorahlab/build/p5/bin; cd /home/claude/p5/t1
exec $B/veylorahd --testnet --p2p-bind-ip 127.0.0.1 --no-igd --no-zmq --fixed-difficulty 1 --detach --non-interactive --disable-dns-checkpoints --out-peers 1 --in-peers 2 --hide-my-port --data-dir node --p2p-bind-port 38080 --rpc-bind-ip 127.0.0.1 --rpc-bind-port 38081 --add-exclusive-node 127.0.0.1:38180 --rpc-max-connections-per-private-ip 400 --rpc-max-connections 800 --log-file node/d.log
