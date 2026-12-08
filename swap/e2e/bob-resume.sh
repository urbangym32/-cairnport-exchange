#!/bin/bash
cd /home/claude/swap/e2e/bob
export CAIRNPORT_SWAP_REGTEST=1 RUST_MIN_STACK=67108864
export CAIRNPORT_VEY_WALLET_RPC=/home/claude/swap/vey-src/build/qa/bin/veylorah-wallet-rpc
exec /home/claude/swap/cps/target/debug/cairnport-swap --testnet --data-base-dir /home/claude/swap/e2e/bob/data resume --swap-id "$1" \
  --electrum-rpc tcp://127.0.0.1:60401 --monero-node-address http://127.0.0.1:48081
