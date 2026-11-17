#!/usr/bin/env bash
# Package the patched Veylorah binaries (docker/Dockerfile.veylorah-haveno) for Haveno.
# Output: build/cairnport-vey-bins-linux-x86_64.tar.gz holding monerod and monero-wallet-rpc
# (veylorahd and veylorah-wallet-rpc renamed, as Haveno expects), deterministic (fixed mtime,
# owner, order, gzip -n), plus build/wallet-bins-SHA256SUMS.
set -euo pipefail
cd "$(dirname "$0")/.."
IMAGE=${IMAGE_TAG:-cairnport/veylorah-core:haveno-patched-732625c}
out=build; rm -rf "$out/bins"; mkdir -p "$out/bins"
cid=$(docker create "$IMAGE")
trap 'docker rm -f "$cid" >/dev/null' EXIT
docker cp "$cid:/usr/local/bin/veylorahd" "$out/bins/monerod"
docker cp "$cid:/usr/local/bin/veylorah-wallet-rpc" "$out/bins/monero-wallet-rpc"
docker cp "$cid:/opt/veylorah/SHA256SUMS" "$out/image-SHA256SUMS"
docker cp "$cid:/opt/veylorah/PATCHED-FILES-SHA256SUMS" "$out/PATCHED-FILES-SHA256SUMS"
chmod 755 "$out/bins/"*
tar --sort=name --mtime='2026-11-17 00:00:00Z' --owner=0 --group=0 --numeric-owner \
    -C "$out/bins" -cf - monerod monero-wallet-rpc | gzip -n -9 > "$out/cairnport-vey-bins-linux-x86_64.tar.gz"
(cd "$out" && sha256sum bins/monerod bins/monero-wallet-rpc cairnport-vey-bins-linux-x86_64.tar.gz) | tee "$out/wallet-bins-SHA256SUMS"
