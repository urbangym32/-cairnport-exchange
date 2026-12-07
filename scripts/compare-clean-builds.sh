#!/usr/bin/env bash
# Review fix 5: build the patched VEY image twice from scratch (--no-cache, separate tags) and compare
# the binaries and the build-stage package lists. Reproducibility is claimed only for what matches.
# Usage: PROXY_CA=... https_proxy=... scripts/compare-clean-builds.sh [out-dir]
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:-evidence/review-fixes/clean-builds}
mkdir -p "$OUT"
for n in a b; do
  NO_CACHE=1 DOCKERFILE=docker/Dockerfile.veylorah-haveno IMAGE_TAG=cairnport/veylorah-core:clean-$n \
    BUILD_LOG="$OUT/build-$n.log" bash scripts/build-image.sh
  docker run --rm --entrypoint sh cairnport/veylorah-core:clean-$n -c \
    'cd /usr/local/bin && sha256sum veylorahd veylorah-wallet-rpc veylorah-wallet-cli; cat /opt/veylorah/PATCHED-FILES-SHA256SUMS' > "$OUT/sha256-$n.txt"
  docker run --rm --entrypoint cat cairnport/veylorah-core:clean-$n /opt/veylorah/src-build-packages.txt > "$OUT/packages-$n.txt"
done
{
  echo "# clean build A vs B ($(date -u +%FT%TZ))"
  if diff -u "$OUT/sha256-a.txt" "$OUT/sha256-b.txt"; then echo "BINARIES IDENTICAL"; else echo "BINARIES DIFFER"; fi
  if diff -u "$OUT/packages-a.txt" "$OUT/packages-b.txt"; then echo "BUILD PACKAGES IDENTICAL ($(wc -l < "$OUT/packages-a.txt") packages)"; else echo "BUILD PACKAGES DIFFER"; fi
  echo "# compared with the image the Phase 4 tests ran (cairnport/veylorah-core:haveno-patched-732625c):"
  docker run --rm --entrypoint sh cairnport/veylorah-core:haveno-patched-732625c -c 'cd /usr/local/bin && sha256sum veylorahd veylorah-wallet-rpc veylorah-wallet-cli' | diff - <(head -3 "$OUT/sha256-a.txt") && echo "SAME AS TESTED IMAGE" || echo "DIFFERENT FROM TESTED IMAGE"
} | tee "$OUT/COMPARISON.txt"
