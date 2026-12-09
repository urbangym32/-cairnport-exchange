#!/usr/bin/env bash
# Test chains for the Tor tests. The "remote" services listen on all addresses, so the apps under test reach
# them at 198.51.100.10 (only through Tor, or the leak firewall counts it) while test helpers use 127.0.0.1.
# Never run this on a machine with a public address.
# Bitcoin regtest + electrs (Docker, host network): bitcoind RPC 127.0.0.1:18443, Electrum 0.0.0.0:60401.
# VEY: isolated QA testnet node (offline, fixed difficulty), RPC 0.0.0.0:48081; helper wallet-rpc 127.0.0.1:48090.
set -euo pipefail
W=${TORTEST:-/home/claude/torswap}
VEY_BIN=${VEY_BIN:-/home/claude/vey/src/build/qa/bin}
mkdir -p "$W/vey"
docker rm -f cp-bitcoind cp-electrs >/dev/null 2>&1 || true
docker volume rm cp-btc >/dev/null 2>&1 || true; docker volume create cp-btc >/dev/null
docker run -d --name cp-bitcoind --network host -v cp-btc:/home/bitcoin/.bitcoin --entrypoint /opt/bitcoin-28.1/bin/bitcoind bitcoin/bitcoin:28.1 \
  -server -regtest -listen=0 -prune=0 -rpcallowip=127.0.0.1 -rpcbind=127.0.0.1 -rpcuser=cp -rpcpassword=cp \
  -fallbackfee=0.0002 -datadir=/home/bitcoin/.bitcoin -rpcport=18443 -txindex=1 >/dev/null
sleep 6
BCLI="docker exec cp-bitcoind /opt/bitcoin-28.1/bin/bitcoin-cli -regtest -rpcuser=cp -rpcpassword=cp -rpcport=18443"
$BCLI createwallet miner >/dev/null && $BCLI -rpcwallet=miner -generate 150 >/dev/null
docker run -d --name cp-electrs --network host -v cp-btc:/home/bitcoin/.bitcoin --entrypoint /build/electrs vulpemventures/electrs:latest \
  --network=regtest --daemon-dir=/home/bitcoin/.bitcoin --daemon-rpc-addr=127.0.0.1:18443 --cookie=cp:cp \
  --http-addr=127.0.0.1:3002 --electrum-rpc-addr=0.0.0.0:60401 --jsonrpc-import >/dev/null
pkill -f "veylorahd.*$W/vey" || true; pkill -f "veylorah-wallet-rpc.*48090" || true; sleep 2
"$VEY_BIN/veylorahd" --testnet --offline --fixed-difficulty 1 --data-dir "$W/vey/node" --rpc-bind-ip 0.0.0.0 --confirm-external-bind \
  --rpc-bind-port 48081 --rpc-restricted-bind-ip 0.0.0.0 --rpc-restricted-bind-port 48089 --p2p-bind-ip 127.0.0.1 --p2p-bind-port 48080 --no-igd --no-zmq --non-interactive --disable-dns-checkpoints \
  --rpc-max-connections-per-private-ip 400 --rpc-max-connections-per-public-ip 400 --rpc-max-connections 800 --detach --log-file "$W/vey/node.log"
sleep 5
nohup "$VEY_BIN/veylorah-wallet-rpc" --testnet --daemon-address 127.0.0.1:48081 --rpc-bind-ip 127.0.0.1 --rpc-bind-port 48090 \
  --disable-rpc-login --wallet-dir "$W/vey/w" --log-file "$W/vey/wrpc.log" > "$W/vey/wrpc.out" 2>&1 &
sleep 4
# reopen the helper's miner wallet if an earlier run made one
if [ -f "$W/vey/w/miner.keys" ]; then
  for i in $(seq 1 30); do
    curl -s --noproxy '*' -X POST http://127.0.0.1:48090/json_rpc \
      -d '{"jsonrpc":"2.0","id":0,"method":"open_wallet","params":{"filename":"miner","password":""}}' 2>/dev/null | grep -q '"result"' && break
    sleep 2
  done
fi
echo chains up
