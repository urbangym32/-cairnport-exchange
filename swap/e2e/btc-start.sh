#!/usr/bin/env bash
# Bitcoin regtest + electrs for Cairnport swap tests (host network, loopback only). Test coins only.
docker rm -f cp-bitcoind cp-electrs >/dev/null 2>&1
docker volume rm cp-btc >/dev/null 2>&1; docker volume create cp-btc >/dev/null
docker run -d --name cp-bitcoind --network host -v cp-btc:/home/bitcoin/.bitcoin --entrypoint /opt/bitcoin-28.1/bin/bitcoind bitcoin/bitcoin:28.1 \
  -server -regtest -acceptnonstdtxn=0 -blocksxor=0 -listen=1 -prune=0 -rpcallowip=127.0.0.1 -rpcbind=127.0.0.1 \
  -rpcuser=cp -rpcpassword=cp -printtoconsole -fallbackfee=0.0002 -datadir=/home/bitcoin/.bitcoin -rpcport=18443 -port=18444 -rest -txindex=1 >/dev/null
sleep 6
docker run -d --name cp-electrs --network host -v cp-btc:/home/bitcoin/.bitcoin --entrypoint /build/electrs vulpemventures/electrs:latest \
  --network=regtest -vv --daemon-dir=/home/bitcoin/.bitcoin --daemon-rpc-addr=127.0.0.1:18443 --cookie=cp:cp \
  --http-addr=127.0.0.1:3002 --electrum-rpc-addr=127.0.0.1:60401 --cors='*' >/dev/null
