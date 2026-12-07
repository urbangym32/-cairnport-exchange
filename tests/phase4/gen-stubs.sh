#!/usr/bin/env bash
# Generate the Python gRPC stubs the Phase 4 tests use (tests/phase4/gen, not committed) from the
# pinned Haveno checkout (v1.13.0 6af6f0bd + patches/haveno). Needs: pip install grpcio grpcio-tools.
set -euo pipefail
HAVENO=${HAVENO:?set HAVENO to the patched Haveno checkout}
cd "$(dirname "$0")"
mkdir -p gen
python3 -m grpc_tools.protoc -I"$HAVENO/proto/src/main/proto" --python_out=gen --grpc_python_out=gen \
  "$HAVENO/proto/src/main/proto/grpc.proto" "$HAVENO/proto/src/main/proto/pb.proto"
