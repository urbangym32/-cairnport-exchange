#!/usr/bin/env bash
# Build monero-java 0.8.65 (woodser/monero-java v0.8.65, 6cdb4efd) with the VEY address-prefix patch as
# 0.8.65-vey9 (0009: a login challenge is answered on its own connection) (0008: no idle keep-alive connections to the node) (0007: Tor mode guard for direct requests) (0002: top fee tier for deposits under backlog; 0003-0006: Phase 5 FCMP++ incomplete multisig sets, Carrot outputs, provable self-payments, proposals without key images) and install it into <haveno>/.localnet/m2, where the patched Haveno resolves it.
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
git -C "$d" apply "$HERE/patches/monero-java/0007-cairnport-tor-mode-direct-request-guard.patch"
git -C "$d" apply "$HERE/patches/monero-java/0008-cairnport-no-idle-node-connections.patch"
git -C "$d" apply "$HERE/patches/monero-java/0009-cairnport-login-answer-on-the-same-connection.patch"
grep -q "<version>0.8.65-vey9</version>" "$d/pom.xml" || { echo "patch did not set version 0.8.65-vey9" >&2; exit 1; }
(cd "$d" && mvn -B -q -Dmaven.test.skip=true -Dmaven.javadoc.skip=true -Dgpg.skip -Dmaven.repo.local="$WORK/m2" \
   -Dproject.build.outputTimestamp=2026-11-17T00:00:00Z package)
# zip timestamps and the pom.properties date differ per build; normalize so the pinned hash holds
python3 -I "$HERE/scripts/normalize-jar.py" --maven "$d/target/monero-java-0.8.65-vey9.jar" "$WORK/monero-java-normalized.jar"
mvn -B -q install:install-file -Dfile="$WORK/monero-java-normalized.jar" -DpomFile="$d/pom.xml" \
   -DlocalRepositoryPath="$OUT" -Dmaven.repo.local="$WORK/m2"
sha256sum "$OUT/io/github/woodser/monero-java/0.8.65-vey9/monero-java-0.8.65-vey9.jar"
echo "expected (verification-metadata.xml, Haveno Tor patch): 06427d4eb9cff5afd9e684f7af7b6fd05817ab93c62ff72571561105098554c7 (vey9, normalized; patches/haveno 0243)"
