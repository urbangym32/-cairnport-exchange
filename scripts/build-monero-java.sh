#!/usr/bin/env bash
# Build monero-java 0.8.65 (woodser/monero-java v0.8.65, 6cdb4efd) with the VEY address-prefix patch as
# 0.8.65-vey2 (0002: top fee tier for deposits under backlog) and install it into <haveno>/.localnet/m2, where the patched Haveno resolves it.
# Only the Java classes are used by Haveno (it talks to monero-wallet-rpc over RPC; the JNI library is not built).
set -euo pipefail
HAVENO=${1:?usage: build-monero-java.sh <haveno checkout> [workdir]}
WORK=${2:-$(mktemp -d)}
OUT=${OUT:-$HAVENO/.localnet/m2}
HERE=$(cd "$(dirname "$0")/.." && pwd)
COMMIT=6cdb4efd12ac8c978008345cbad4f961533bc890
d=$WORK/monero-java
if [[ ! -d $d/.git ]]; then git init -q "$d"; git -C "$d" remote add origin https://github.com/woodser/monero-java; fi
git -C "$d" fetch -q --depth 1 origin "$COMMIT"
git -C "$d" checkout -q --detach FETCH_HEAD
git -C "$d" checkout -q -- .
git -C "$d" apply "$HERE/patches/monero-java/0001-veylorah-address-prefixes.patch"
git -C "$d" apply "$HERE/patches/monero-java/0002-top-fee-tier.patch"
grep -q "<version>0.8.65-vey2</version>" "$d/pom.xml" || { echo "patch did not set version 0.8.65-vey2" >&2; exit 1; }
(cd "$d" && mvn -B -q -Dmaven.test.skip=true -Dmaven.javadoc.skip=true -Dgpg.skip -Dmaven.repo.local="$WORK/m2" \
   -Dproject.build.outputTimestamp=2026-11-17T00:00:00Z package)
mvn -B -q install:install-file -Dfile="$d/target/monero-java-0.8.65-vey2.jar" -DpomFile="$d/pom.xml" \
   -DlocalRepositoryPath="$OUT" -Dmaven.repo.local="$WORK/m2"
sha256sum "$OUT/io/github/woodser/monero-java/0.8.65-vey2/monero-java-0.8.65-vey2.jar"
echo "expected (verification-metadata.xml, Haveno patch 0022): 64fab9dcfa849055381f0f6e6eabeefa565437a9ac7d892d98abf12567c49c1c"
