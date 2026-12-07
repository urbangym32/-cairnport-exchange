#!/usr/bin/env bash
# Build monero-java 0.8.65 (woodser/monero-java v0.8.65, 6cdb4efd) with the VEY address-prefix patch as
# 0.8.65-vey6 (0002: top fee tier for deposits under backlog; 0003-0006: Phase 5 FCMP++ incomplete multisig sets, Carrot outputs, provable self-payments, proposals without key images) and install it into <haveno>/.localnet/m2, where the patched Haveno resolves it.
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
git -C "$d" apply "$HERE/patches/monero-java/0003-cairnport-phase-5-incomplete-FCMP-multisig-sets-have.patch"
git -C "$d" apply "$HERE/patches/monero-java/0004-cairnport-phase-5-parse-FCMP-Carrot-output-targets-c.patch"
git -C "$d" apply "$HERE/patches/monero-java/0005-cairnport-phase-5-provable-self-payments.patch"
git -C "$d" apply "$HERE/patches/monero-java/0006-cairnport-phase-5-fcmp-multisig-proposal-no-key-images.patch"
grep -q "<version>0.8.65-vey6</version>" "$d/pom.xml" || { echo "patch did not set version 0.8.65-vey6" >&2; exit 1; }
(cd "$d" && mvn -B -q -Dmaven.test.skip=true -Dmaven.javadoc.skip=true -Dgpg.skip -Dmaven.repo.local="$WORK/m2" \
   -Dproject.build.outputTimestamp=2026-11-17T00:00:00Z package)
mvn -B -q install:install-file -Dfile="$d/target/monero-java-0.8.65-vey6.jar" -DpomFile="$d/pom.xml" \
   -DlocalRepositoryPath="$OUT" -Dmaven.repo.local="$WORK/m2"
sha256sum "$OUT/io/github/woodser/monero-java/0.8.65-vey6/monero-java-0.8.65-vey6.jar"
echo "expected (verification-metadata.xml, Haveno patch 0038): 8c76bc0225f86a10e9a7ef30c3dbc7821057f5406d637cae61fd62515acb2d82 (Phase 5 vey6)"
