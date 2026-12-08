#!/usr/bin/env bash
set -e
cd /home/claude/swap/vey-src/build/qa
Q="-DVEYLORAH_TESTNET_MINER_PRIVACY_HEIGHT=60 -DVEYLORAH_TESTNET_V17_HEIGHT=120 -DVEYLORAH_TESTNET_V18_HEIGHT=140"
cmake ../.. -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTS=OFF -DCMAKE_C_FLAGS="$Q" -DCMAKE_CXX_FLAGS="$Q" > cmake.log 2>&1
make -j4 daemon simplewallet wallet_rpc_server > make.log 2>&1
echo BUILD-DONE
