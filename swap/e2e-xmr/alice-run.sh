#!/usr/bin/env bash
cd /home/claude/swap/e2e-xmr/alice
export CAIRNPORT_SWAP_REGTEST=1 CAIRNPORT_XMR_WALLET_RPC=${SELLER_WALLET_RPC:-/home/claude/swap/xmr/monero-src/build/rel/bin/monero-wallet-rpc} RUST_BACKTRACE=1 RUST_MIN_STACK=67108864
exec ${ASB_BIN:-/home/claude/swap/e2e-xmr/asb-xmr} --testnet --config config.toml start "$@" >> asb.out 2>&1
