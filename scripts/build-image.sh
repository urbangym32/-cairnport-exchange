#!/usr/bin/env bash
# Build the Veylorah core image. Optional: PROXY_CA=<file> and https_proxy for proxied build hosts.
set -euo pipefail
cd "$(dirname "$0")/.."
args=()
if [[ -n "${PROXY_CA:-}" ]]; then args+=(--secret "id=ca,src=$PROXY_CA"); fi
if [[ -n "${https_proxy:-}" ]]; then args+=(--network host --build-arg "https_proxy=$https_proxy"); fi
mkdir -p evidence

# Source checks before building (security review L6).
# 1. The checksum list must be the one published in poliwagmuk/veylorah-wallet at
#    732625caf955a0d833de0c3273f1e5477e254baf. Pinning its hash here means a change
#    to vendor/ cannot also quietly change the list that checks it.
SUMS_SHA256=e51940489801cd35351632ba47888bda8fe5a837cf3818c8223c798eae9cdade
echo "$SUMS_SHA256  vendor/CORE-SOURCE-SHA256SUMS" | sha256sum -c --quiet
# 2. Every listed file matches, and there are no unlisted files. The list uses
#    core/... paths; vendor/veylorah-core is that core/ tree.
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
ln -s "$PWD/vendor/veylorah-core" "$tmp/core"
(cd "$tmp" && sha256sum -c --quiet "$OLDPWD/vendor/CORE-SOURCE-SHA256SUMS")
listed=$(awk '{print $2}' vendor/CORE-SOURCE-SHA256SUMS | sort)
present=$(cd "$tmp" && find -L core -type f | sort)
if [[ "$listed" != "$present" ]]; then
  echo "vendor/veylorah-core has files not in CORE-SOURCE-SHA256SUMS (or is missing some):" >&2
  diff <(echo "$listed") <(echo "$present") >&2 || true
  exit 1
fi
echo "source checks passed: $(echo "$listed" | wc -l) files"
DOCKER_BUILDKIT=1 docker build --progress=plain ${NO_CACHE:+--no-cache} "${args[@]}" -f "${DOCKERFILE:-docker/Dockerfile.veylorah}" \
  -t "${IMAGE_TAG:-cairnport/veylorah-core:candidate2-732625c}" . 2>&1 | tee "${BUILD_LOG:-evidence/docker-build.log}"
