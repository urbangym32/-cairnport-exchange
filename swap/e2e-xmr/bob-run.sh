#!/bin/bash
cd /home/claude/swap/e2e-xmr/bob
export CAIRNPORT_SWAP_REGTEST=1 RUST_MIN_STACK=67108864
export CAIRNPORT_XMR_WALLET_RPC=/home/claude/swap/xmr/monero-src/build/rel/bin/monero-wallet-rpc
exec /home/claude/swap/e2e-xmr/buyer-xmr --testnet --data-base-dir /home/claude/swap/e2e-xmr/bob/data buy-xmr \
  --seller /ip4/127.0.0.1/tcp/9949/p2p/12D3KooWGbhRe4PcQ5NVMzfUCfqGtqNB6HaQ2pRJ62N1YnKZQuT3 \
  --max-price ${MAX_PRICE:-0.004} \
  --receive-address $(cat xmr-address.txt) \
  --electrum-rpc tcp://127.0.0.1:60401 \
  --monero-node-address http://127.0.0.1:58081 "$@"
