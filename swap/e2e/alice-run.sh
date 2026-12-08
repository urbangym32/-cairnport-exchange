#!/usr/bin/env bash
cd /home/claude/swap/e2e/alice
export CAIRNPORT_SWAP_REGTEST=1 CAIRNPORT_VEY_WALLET_RPC=/home/claude/swap/vey-src/build/qa/bin/veylorah-wallet-rpc RUST_BACKTRACE=1
exec ${ASB_BIN:-/home/claude/swap/e2e/asb-normal} --testnet --config config.toml start >> asb.out 2>&1
