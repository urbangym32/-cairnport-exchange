#!/usr/bin/env bash
# Review fix 5 regression test: a failing build script piped through tee must fail the Docker build.
# 1. Current Dockerfiles, with BUILD_SCRIPT pointed at a script that exits 3: docker build must fail
#    and must not tag an image.
# 2. Control: the same failing script in the PR 1 (b880922) Dockerfile, which ran RUN under /bin/sh
#    without pipefail. Shows the defect the fix removes (expected: the build wrongly succeeds).
# Usage: tests/build/check-build-failure.sh [results-file]
set -uo pipefail
cd "$(dirname "$0")/../.."
OUT=${1:-evidence/review-fixes/build-failure-check.txt}
mkdir -p "$(dirname "$OUT")"
args=()
if [[ -f /root/.ccr/ca-bundle.crt ]]; then args+=(--secret id=ca,src=/root/.ccr/ca-bundle.crt); fi
if [[ -n "${https_proxy:-${HTTPS_PROXY:-}}" ]]; then args+=(--network host --build-arg "https_proxy=${https_proxy:-$HTTPS_PROXY}"); fi
status=0
: > "$OUT"
for df in docker/Dockerfile.veylorah docker/Dockerfile.veylorah-haveno; do
  tag=cairnport/build-failure-test:$(basename "$df" | tr . -)
  docker image rm -f "$tag" >/dev/null 2>&1
  DOCKER_BUILDKIT=1 docker build --progress=plain "${args[@]}" --build-arg BUILD_SCRIPT=/src/tests-build/failing-build.sh \
    --target build -f "$df" -t "$tag" . > "$OUT.$(basename "$df").log" 2>&1
  rc=$?
  tagged=$(docker image inspect "$tag" >/dev/null 2>&1 && echo yes || echo no)
  if [[ $rc -ne 0 && $tagged == no ]]; then r=PASS; else r=FAIL; status=1; fi
  echo "$r $df: failing build script -> docker build exit=$rc, image tagged=$tagged (expected non-zero, no)" | tee -a "$OUT"
done
# control: PR 1 Dockerfile without pipefail
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
git show b880922:docker/Dockerfile.veylorah | sed 's#bash mainnet/build-linux.sh#bash /src/tests-build/failing-build.sh#; s#^COPY vendor/veylorah-core /src/core#COPY tests/build /src/tests-build\nCOPY vendor/veylorah-core /src/core#' > "$tmp/Dockerfile.pr1"
tag=cairnport/build-failure-test:pr1-control
docker image rm -f "$tag" >/dev/null 2>&1
DOCKER_BUILDKIT=1 docker build --progress=plain "${args[@]}" --target build -f "$tmp/Dockerfile.pr1" -t "$tag" . > "$OUT.pr1-control.log" 2>&1
rc=$?
tagged=$(docker image inspect "$tag" >/dev/null 2>&1 && echo yes || echo no)
echo "OBSERVED control (PR 1 Dockerfile, /bin/sh without pipefail): failing build script -> docker build exit=$rc, image tagged=$tagged (the defect: expected exit=0, tagged=yes)" | tee -a "$OUT"
docker image rm -f cairnport/build-failure-test:pr1-control cairnport/build-failure-test:Dockerfile-veylorah cairnport/build-failure-test:Dockerfile-veylorah-haveno >/dev/null 2>&1
exit $status
