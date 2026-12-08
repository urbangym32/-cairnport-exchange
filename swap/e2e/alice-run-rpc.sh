#!/bin/bash
cd /home/claude/swap/e2e/alice
export CAIRNPORT_SWAP_REGTEST=1 CAIRNPORT_VEY_WALLET_RPC=/home/claude/swap/vey-src/build/qa/bin/veylorah-wallet-rpc
exec ${ASB_BIN:-/home/claude/swap/e2e/asb-normal} --testnet --config config.toml start --rpc-bind-host ${RPC_HOST:-127.0.0.1} --rpc-bind-port 9945 --rpc-auth-file /home/claude/swap/e2e/alice/rpc-auth.txt >> asb.out 2>&1
