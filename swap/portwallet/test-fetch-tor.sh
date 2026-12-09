#!/usr/bin/env bash
# Offline test of fetch-tor.sh with a throwaway signing key: a good bundle passes; a wrong key,
# a changed bundle, a changed checksum list, an inline (non-detached) signature and a bad version
# string are all refused.
set -uo pipefail
S=$(cd "$(dirname "$0")" && pwd)/fetch-tor.sh
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export GNUPGHOME=$T/g; mkdir -m700 "$GNUPGHOME"
gpg --batch --quiet --passphrase '' --quick-gen-key "Test <t@example.invalid>" ed25519 sign never 2>/dev/null
gpg --batch --quiet --passphrase '' --quick-gen-key "Other <o@example.invalid>" ed25519 sign never 2>/dev/null
fpr() { gpg --with-colons --list-keys "$1" | awk -F: '$1=="fpr"{print $10;exit}'; }
FPR=$(fpr t@example.invalid); OFPR=$(fpr o@example.invalid)
gpg --armor --export t@example.invalid > "$T/key.asc"; gpg --armor --export o@example.invalid > "$T/other.asc"
mkdir -p "$T/d/tor" "$T/d/data" "$T/dist"
printf '#!/bin/sh\n' > "$T/d/tor/tor"; echo lib > "$T/d/tor/libevent.so"; echo g > "$T/d/data/geoip"
F=tor-expert-bundle-linux-x86_64-9.9.tar.gz
tar -czf "$T/dist/$F" -C "$T/d" tor data
(cd "$T/dist" && sha256sum "$F" > sha256sums-signed-build.txt \
  && gpg --batch --quiet -u t@example.invalid --armor --detach-sign -o sha256sums-signed-build.txt.asc sha256sums-signed-build.txt)
unset GNUPGHOME
fails=0
run() { # name expect(0|1) dist key fpr [version]
  TOR_LOCAL_DIR=$3 TOR_SIGNING_KEY_FILE=$4 TOR_SIGNING_KEY_FPR=$5 "$S" "${6:-9.9}" linux-x86_64 "$T/out-$1" >/dev/null 2>"$T/err"
  rc=$?; [ $rc -ne 0 ] && rc=1
  if [ "$rc" = "$2" ]; then echo "PASS $1"; else echo "FAIL $1 (rc $rc): $(cat "$T/err")"; fails=$((fails+1)); fi
}
run good 0 "$T/dist" "$T/key.asc" "$FPR"
run wrong-key 1 "$T/dist" "$T/other.asc" "$OFPR"
cp -r "$T/dist" "$T/d2"; echo x >> "$T/d2/$F"; run changed-bundle 1 "$T/d2" "$T/key.asc" "$FPR"
cp -r "$T/dist" "$T/d3"; echo "00 x" >> "$T/d3/sha256sums-signed-build.txt"; run changed-list 1 "$T/d3" "$T/key.asc" "$FPR"
# Inline-signed message whose own content lists a different (evil) bundle hash.
cp -r "$T/dist" "$T/d4"; echo evil >> "$T/d4/$F"
(cd "$T/d4" && sha256sum "$F" > evil.txt && GNUPGHOME=$T/g gpg --batch --yes --quiet -u t@example.invalid --armor --sign -o sha256sums-signed-build.txt.asc evil.txt)
run inline-signature 1 "$T/d4" "$T/key.asc" "$FPR"
run bad-version 1 "$T/dist" "$T/key.asc" "$FPR" '9.9;rm'
[ $fails = 0 ] && echo "all fetch-tor checks passed" || { echo "$fails failed"; exit 1; }
