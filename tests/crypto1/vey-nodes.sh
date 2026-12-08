#!/usr/bin/env bash
# Crypto payments stage 1: isolated QA-height Veylorah FCMP++ testnet (v18 at 140), node A (RPC 38081) with its only
# peer node B (RPC 38181), loopback only. Same flags as tests/phase5/start-node-a.sh.
set -euo pipefail
B=${VEY_BIN:-/home/claude/p5/veylorah/build/bin}
D=${VEY_DATA:-/home/claude/crypto1/vey}
mkdir -p "$D/a" "$D/b"
common=(--testnet --p2p-bind-ip 127.0.0.1 --no-igd --no-zmq --fixed-difficulty 1 --detach --non-interactive
        --disable-dns-checkpoints --out-peers 1 --in-peers 2 --hide-my-port --rpc-bind-ip 127.0.0.1
        --rpc-max-connections-per-private-ip 400 --rpc-max-connections 800)
"$B/veylorahd" "${common[@]}" --data-dir "$D/a" --p2p-bind-port 38080 --rpc-bind-port 38081 --add-exclusive-node 127.0.0.1:38180 --log-file "$D/a/d.log"
"$B/veylorahd" "${common[@]}" --data-dir "$D/b" --p2p-bind-port 38180 --rpc-bind-port 38181 --add-exclusive-node 127.0.0.1:38080 --log-file "$D/b/d.log"
