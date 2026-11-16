#!/usr/bin/env bash
# Build the Veylorah core image. Optional: PROXY_CA=<file> and https_proxy for proxied build hosts.
set -euo pipefail
cd "$(dirname "$0")/.."
args=()
if [[ -n "${PROXY_CA:-}" ]]; then args+=(--secret "id=ca,src=$PROXY_CA"); fi
if [[ -n "${https_proxy:-}" ]]; then args+=(--network host --build-arg "https_proxy=$https_proxy"); fi
mkdir -p evidence
DOCKER_BUILDKIT=1 docker build --progress=plain "${args[@]}" -f docker/Dockerfile.veylorah \
  -t cairnport/veylorah-core:candidate2-732625c . 2>&1 | tee evidence/docker-build.log
