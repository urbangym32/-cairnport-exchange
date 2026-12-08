#!/usr/bin/env bash
docker exec cp-bitcoind /opt/bitcoin-28.1/bin/bitcoin-cli -regtest -rpcuser=cp -rpcpassword=cp -rpcport=18443 "$@"
