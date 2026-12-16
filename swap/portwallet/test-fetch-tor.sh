#!/usr/bin/env bash
# Offline test of fetch-tor.sh with a throwaway signing key: a good bundle passes; a wrong key,
# a changed bundle, a changed checksum list, an inline (non-detached) signature, a signature by a
# revoked signing subkey, a signature by an expired key or by an expired signing subkey, and a bad
# version string are all refused. A key with an expired OLD subkey, signed by its current subkey, passes.
set -uo pipefail
S=$(cd "$(dirname "$0")" && pwd)/fetch-tor.sh
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export GNUPGHOME=$T/g; mkdir -m700 "$GNUPGHOME"
gpg --batch --quiet --passphrase '' --quick-gen-key "Test <t@example.invalid>" ed25519 sign never 2>/dev/null
gpg --batch --quiet --passphrase '' --quick-gen-key "Other <o@example.invalid>" ed25519 sign never 2>/dev/null
fpr() { gpg --with-colons --list-keys "$1" | awk -F: '$1=="fpr"{print $10;exit}'; }
FPR=$(fpr t@example.invalid); OFPR=$(fpr o@example.invalid)
gpg --armor --export t@example.invalid > "$T/key.asc"; gpg --armor --export o@example.invalid > "$T/other.asc"
mkdir -p "$T/d/tor/pluggable_transports" "$T/d/data" "$T/dist"
printf '#!/bin/sh\n' > "$T/d/tor/tor"; echo lib > "$T/d/tor/libevent.so"; echo g > "$T/d/data/geoip"
for f in lyrebird conjure-client; do printf '#!/bin/sh\n' > "$T/d/tor/pluggable_transports/$f"; done
# Tor Browser 16 layout: snowflake runs through lyrebird, Linux lines carry no ${pt_ext}.
cat > "$T/d/tor/pluggable_transports/pt_config.json" <<'JSON'
{ "pluggableTransports" : {
    "lyrebird" : "ClientTransportPlugin meek_lite,obfs2,obfs3,obfs4,scramblesuit,webtunnel exec ${pt_path}lyrebird",
    "snowflake": "ClientTransportPlugin snowflake exec ${pt_path}lyrebird",
    "conjure" : "ClientTransportPlugin conjure exec ${pt_path}conjure-client -registerURL https://registration.refraction.network/api" } }
JSON
F=tor-expert-bundle-linux-x86_64-9.9.tar.gz
tar -czf "$T/dist/$F" -C "$T/d" tor data
(cd "$T/dist" && sha256sum "$F" > sha256sums-signed-build.txt \
  && gpg --batch --quiet -u t@example.invalid --armor --detach-sign -o sha256sums-signed-build.txt.asc sha256sums-signed-build.txt)
unset GNUPGHOME
fails=0
run() { # name expect(0|1) dist key fpr [version]
  TOR_LOCAL_DIR=$3 TOR_SIGNING_KEY_FILE=$4 TOR_SIGNING_KEY_FPR=$5 "$S" "${6:-9.9}" linux-x86_64 "$T/out-$1" >/dev/null 2>"$T/err"
  rc=$?; [ $rc -ne 0 ] && rc=1
  why=""; [ $rc = 1 ] && why=" ($(head -1 "$T/err"))"
  if [ "$rc" = "$2" ]; then echo "PASS $1$why"; else echo "FAIL $1 (rc $rc): $(cat "$T/err")"; fails=$((fails+1)); fi
}
run good 0 "$T/dist" "$T/key.asc" "$FPR"
# Second sweep TOR-1: lyrebird and pt_config.json are shipped, conjure is not.
for f in lyrebird pt_config.json; do
  if [ -f "$T/out-good/pluggable_transports/$f" ]; then echo "PASS ships $f"; else echo "FAIL $f not shipped"; fails=$((fails+1)); fi
done
if [ -x "$T/out-good/pluggable_transports/lyrebird" ]; then echo "PASS lyrebird executable"; else echo "FAIL lyrebird not executable"; fails=$((fails+1)); fi
if [ -e "$T/out-good/pluggable_transports/conjure-client" ]; then echo "FAIL conjure-client shipped"; fails=$((fails+1)); else echo "PASS conjure-client left out"; fi
signed_dist() { # src-dir dist-dir
  mkdir -p "$2"; tar -czf "$2/$F" -C "$1" tor data
  (cd "$2" && sha256sum "$F" > sha256sums-signed-build.txt \
    && GNUPGHOME=$T/g gpg --batch --quiet -u t@example.invalid --armor --detach-sign -o sha256sums-signed-build.txt.asc sha256sums-signed-build.txt)
}
# Older bundles (Tor Browser 15) with a separate snowflake-client still work and ship it.
mkdir -p "$T/pt8/x"; cp -r "$T/d/tor" "$T/d/data" "$T/pt8/x/"; printf '#!/bin/sh\n' > "$T/pt8/x/tor/pluggable_transports/snowflake-client"
sed -i 's|snowflake exec ${pt_path}lyrebird|snowflake exec ${pt_path}snowflake-client|' "$T/pt8/x/tor/pluggable_transports/pt_config.json"
signed_dist "$T/pt8/x" "$T/ptdist8"; run old-layout 0 "$T/ptdist8" "$T/key.asc" "$FPR"
if [ -x "$T/out-old-layout/pluggable_transports/snowflake-client" ]; then echo "PASS old layout ships snowflake-client"; else echo "FAIL old layout lost snowflake-client"; fails=$((fails+1)); fi
# Snowflake named for a program the bundle lacks stops the build.
mkdir -p "$T/pt7/x"; cp -r "$T/pt8/x/tor" "$T/d/data" "$T/pt7/x/"; rm "$T/pt7/x/tor/pluggable_transports/snowflake-client"
signed_dist "$T/pt7/x" "$T/ptdist7"; run snowflake-program-missing 1 "$T/ptdist7" "$T/key.asc" "$FPR"
# No snowflake line at all stops the build.
mkdir -p "$T/pt6/x"; cp -r "$T/d/tor" "$T/d/data" "$T/pt6/x/"; sed -i '/"snowflake"/d' "$T/pt6/x/tor/pluggable_transports/pt_config.json"
signed_dist "$T/pt6/x" "$T/ptdist6"; run no-snowflake-line 1 "$T/ptdist6" "$T/key.asc" "$FPR"
# A bundle without lyrebird stops the build.
mkdir -p "$T/d9/x"; cp -r "$T/d/tor" "$T/d/data" "$T/d9/x/"; rm "$T/d9/x/tor/pluggable_transports/lyrebird"
signed_dist "$T/d9/x" "$T/dist9"
run no-transports 1 "$T/dist9" "$T/key.asc" "$FPR"
run wrong-key 1 "$T/dist" "$T/other.asc" "$OFPR"
cp -r "$T/dist" "$T/d2"; echo x >> "$T/d2/$F"; run changed-bundle 1 "$T/d2" "$T/key.asc" "$FPR"
cp -r "$T/dist" "$T/d3"; echo "00 x" >> "$T/d3/sha256sums-signed-build.txt"; run changed-list 1 "$T/d3" "$T/key.asc" "$FPR"
# Inline-signed message whose own content lists a different (evil) bundle hash.
cp -r "$T/dist" "$T/d4"; echo evil >> "$T/d4/$F"
(cd "$T/d4" && sha256sum "$F" > evil.txt && GNUPGHOME=$T/g gpg --batch --yes --quiet -u t@example.invalid --armor --sign -o sha256sums-signed-build.txt.asc evil.txt)
run inline-signature 1 "$T/d4" "$T/key.asc" "$FPR"
run bad-version 1 "$T/dist" "$T/key.asc" "$FPR" '9.9;rm'
# Signing subkey of the pinned primary, revoked after it signed (review D-4).
export GNUPGHOME=$T/g
gpg --batch --quiet --passphrase '' --quick-gen-key "Rev <r@example.invalid>" ed25519 cert never 2>/dev/null
RFPR=$(fpr r@example.invalid)
gpg --batch --quiet --passphrase '' --quick-add-key "$RFPR" ed25519 sign never 2>/dev/null
SUB=$(gpg --with-colons --list-keys r@example.invalid | awk -F: '$1=="sub"{getline; print $10; exit}')
cp -r "$T/dist" "$T/d5"
(cd "$T/d5" && gpg --batch --yes --quiet -u "$SUB!" --armor --detach-sign -o sha256sums-signed-build.txt.asc sha256sums-signed-build.txt)
gpg --armor --export r@example.invalid > "$T/rev-good.asc"
# Revoke the subkey (gpg --edit-key, scripted).
printf 'key 1\nrevkey\ny\n0\n\ny\nsave\n' | gpg --batch --yes --quiet --pinentry-mode loopback --passphrase '' --command-fd 0 --edit-key "$RFPR" 2>/dev/null
gpg --armor --export r@example.invalid > "$T/rev.asc"
# A primary key that has expired since it signed (expiry set in the past with faked time).
gpg --batch --quiet --passphrase '' --faked-system-time 20200101T000000 --quick-gen-key "Exp <x@example.invalid>" ed25519 sign 2021-01-01 2>/dev/null
XFPR=$(fpr x@example.invalid)
cp -r "$T/dist" "$T/d6"
(cd "$T/d6" && gpg --batch --yes --quiet --faked-system-time 20200601T000000 -u x@example.invalid --armor --detach-sign -o sha256sums-signed-build.txt.asc sha256sums-signed-build.txt 2>/dev/null)
gpg --armor --export x@example.invalid > "$T/exp.asc"
# Expired old signing subkey + current signing subkey (how the Tor Browser key rotates): the
# current subkey signs. gpg prints KEYEXPIRED for the old subkey; that must not refuse the list.
gpg --batch --quiet --passphrase '' --faked-system-time 20190101T000000 --quick-gen-key "Rot <rot@example.invalid>" ed25519 cert never 2>/dev/null
ROTFPR=$(fpr rot@example.invalid)
gpg --batch --quiet --passphrase '' --faked-system-time 20190101T000000 --quick-add-key "$ROTFPR" ed25519 sign 2021-01-01 2>/dev/null
gpg --batch --quiet --passphrase '' --quick-add-key "$ROTFPR" ed25519 sign never 2>/dev/null
subs() { gpg --with-colons --list-keys "$1" | awk -F: '$1=="sub"{getline; print $10}'; }
OLDSUB=$(subs rot@example.invalid | sed -n 1p); CURSUB=$(subs rot@example.invalid | sed -n 2p)
cp -r "$T/dist" "$T/d7"
(cd "$T/d7" && gpg --batch --yes --quiet -u "$CURSUB!" --armor --detach-sign -o sha256sums-signed-build.txt.asc sha256sums-signed-build.txt)
# The same key, but the list is signed by the old subkey while it was valid (it has expired since).
cp -r "$T/dist" "$T/d8"
(cd "$T/d8" && gpg --batch --yes --quiet --faked-system-time 20200101T000000 -u "$OLDSUB!" --armor --detach-sign -o sha256sums-signed-build.txt.asc sha256sums-signed-build.txt 2>/dev/null)
gpg --armor --export rot@example.invalid > "$T/rot.asc"
unset GNUPGHOME
run expired-old-subkey-current-signs 0 "$T/d7" "$T/rot.asc" "$ROTFPR"
run expired-signing-subkey 1 "$T/d8" "$T/rot.asc" "$ROTFPR"
run subkey-before-revocation 0 "$T/d5" "$T/rev-good.asc" "$RFPR"
run revoked-subkey 1 "$T/d5" "$T/rev.asc" "$RFPR"
run expired-key 1 "$T/d6" "$T/exp.asc" "$XFPR"
[ $fails = 0 ] && echo "all fetch-tor checks passed" || { echo "$fails failed"; exit 1; }
