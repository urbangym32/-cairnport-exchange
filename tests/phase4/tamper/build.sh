#!/usr/bin/env bash
# Builds multisig_tamper inside the build stage of docker/Dockerfile.veylorah-haveno (the pinned VEY wallet source with
# patches/haveno-monero applied), compiled and linked exactly like veylorah-wallet-rpc. Output: tests/phase4/tamper/multisig_tamper
#   docker build --target build -f docker/Dockerfile.veylorah-haveno -t cairnport/vey-build:tamper .   (once)
set -euo pipefail
cd "$(dirname "$0")"
D=/src/core/build/release/src/wallet
docker run --rm -v "$PWD":/t cairnport/vey-build:tamper bash -c "
  set -e; cd $D
  F=CMakeFiles/wallet_rpc_server.dir/flags.make
  defs=\$(sed -n 's/^CXX_DEFINES = //p' \$F); incs=\$(sed -n 's/^CXX_INCLUDES = //p' \$F); flags=\$(sed -n 's/^CXX_FLAGS = //p' \$F)
  eval c++ \$defs \$incs \$flags -c /t/multisig_tamper.cpp -o /tmp/multisig_tamper.o
  link=\$(cat CMakeFiles/wallet_rpc_server.dir/link.txt | sed 's#CMakeFiles/wallet_rpc_server.dir/wallet_rpc_server.cpp.o#/tmp/multisig_tamper.o#; s#-o ../../bin/veylorah-wallet-rpc#-o /t/multisig_tamper#')
  eval \$link
  sha256sum /t/multisig_tamper"
