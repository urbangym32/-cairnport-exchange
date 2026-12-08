#!/bin/bash
cd /home/claude/swap/e2e/bob
export CAIRNPORT_SWAP_REGTEST=1 RUST_MIN_STACK=67108864
export CAIRNPORT_VEY_WALLET_RPC=/home/claude/swap/vey-src/build/qa/bin/veylorah-wallet-rpc
exec /home/claude/swap/cps/target/debug/cairnport-swap --testnet --data-base-dir /home/claude/swap/e2e/bob/data buy-vey \
  --seller /ip4/127.0.0.1/tcp/9939/p2p/12D3KooWCvQ33UG4uAcfdzUdBeyXhRudC918X4DWNgs3upfsFZZL \
  --max-price ${MAX_PRICE:-0.0001} \
  --receive-address $(cat vey-address.txt) \
  --electrum-rpc tcp://127.0.0.1:60401 \
  --monero-node-address http://127.0.0.1:48081 "$@"
