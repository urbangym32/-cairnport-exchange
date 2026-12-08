#!/usr/bin/env bash
set -e
cd /home/claude/swap/xmr/monero-src/build/rel
cmake ../.. -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTS=OFF > cmake.log 2>&1
make -j4 daemon wallet_rpc_server > make.log 2>&1
echo BUILD-DONE
