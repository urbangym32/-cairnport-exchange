#!/bin/bash
cd /home/claude/swap/e2e-xmr/bob
export CAIRNPORT_SWAP_REGTEST=1 RUST_MIN_STACK=67108864
export CAIRNPORT_XMR_WALLET_RPC=/home/claude/swap/xmr/monero-src/build/rel/bin/monero-wallet-rpc
exec /home/claude/swap/e2e-xmr/buyer-xmr --testnet --data-base-dir /home/claude/swap/e2e-xmr/bob/data resume --swap-id "$1" \
  --electrum-rpc tcp://127.0.0.1:60401 \
  --monero-node-address http://127.0.0.1:58081 
