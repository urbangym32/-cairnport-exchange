#!/usr/bin/env bash
# Download the Tor Project's Tor Expert Bundle for one platform, check it against the Tor Project's
# signed checksum list, and lay it out as Portwallet's built-in Tor folder.
#
#   fetch-tor.sh VERSION PLATFORM OUTDIR
#     VERSION   Tor Browser release that carries the bundle, e.g. 15.0.3
#     PLATFORM  linux-x86_64 | windows-x86_64 | macos-aarch64 | macos-x86_64
#     OUTDIR    receives tor (or tor.exe), its libraries, geoip, geoip6 and VERSION.txt
#
# Trust: the checksum list must carry a good signature from the Tor Browser signing key whose
# fingerprint is pinned below (TOR_SIGNING_KEY_FPR), and the bundle's SHA-256 must be in that
# list. Anything else stops the build. Set TOR_DIST to use a mirror (the signature still decides).
set -euo pipefail
VERSION=${1:?version}; PLATFORM=${2:?platform}; OUT=${3:?outdir}
TOR_DIST=${TOR_DIST:-https://dist.torproject.org/torbrowser}
# Older releases move here once dist.torproject.org drops them.
TOR_ARCHIVE=${TOR_ARCHIVE:-https://archive.torproject.org/tor-package-archive/torbrowser}
# Tor Browser Developers (signing key), https://support.torproject.org/tbb/how-to-verify-signature/
TOR_SIGNING_KEY_FPR=${TOR_SIGNING_KEY_FPR:-EF6E286DDA85EA2A4BA7DE684E2C6E8793298290}
[[ "$VERSION" =~ ^[0-9]+(\.[0-9]+){1,3}$ ]] || { echo "bad version $VERSION" >&2; exit 2; }
case $PLATFORM in linux-x86_64|windows-x86_64|macos-aarch64|macos-x86_64) ;; *) echo "bad platform $PLATFORM" >&2; exit 2;; esac

WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
export GNUPGHOME="$WORK/gnupg"; mkdir -m 700 "$GNUPGHOME"
FILE="tor-expert-bundle-$PLATFORM-$VERSION.tar.gz"
SUMS=sha256sums-signed-build.txt

if [ -n "${TOR_SIGNING_KEY_FILE:-}" ]; then
  gpg --batch --quiet --import "$TOR_SIGNING_KEY_FILE"
else
  gpg --batch --quiet --auto-key-locate nodefault,wkd --locate-keys torbrowser@torproject.org >/dev/null
fi
# Only the pinned key may vouch for the checksums.
gpg --batch --with-colons --list-keys | awk -F: '$1=="fpr"{print $10}' | grep -qx "$TOR_SIGNING_KEY_FPR" \
  || { echo "Tor signing key $TOR_SIGNING_KEY_FPR not found" >&2; exit 1; }

fetch() {
  if [ -n "${TOR_LOCAL_DIR:-}" ]; then cp "$TOR_LOCAL_DIR/$1" "$WORK/$1"; return; fi
  curl -fsSL --proto '=https' --tlsv1.2 -o "$WORK/$1" "$TOR_DIST/$VERSION/$1" \
    || curl -fsSL --proto '=https' --tlsv1.2 -o "$WORK/$1" "$TOR_ARCHIVE/$VERSION/$1"
}
fetch "$SUMS"; fetch "$SUMS.asc"; fetch "$FILE"

# The .asc must be a detached signature only: a signed message would make gpg check the data
# inside it instead of the checksum file.
if gpg --batch --list-packets "$WORK/$SUMS.asc" 2>/dev/null | grep -qE '^:(literal data|compressed|onepass_sig) packet'; then
  echo "$SUMS.asc is not a detached signature" >&2; exit 1
fi
# --status-fd: accept only a VALIDSIG from the pinned primary key (or its subkey with that primary).
gpg --batch --status-fd 3 --verify "$WORK/$SUMS.asc" "$WORK/$SUMS" 3>"$WORK/status" 2>/dev/null \
  || { echo "signature check of $SUMS failed" >&2; exit 1; }
awk '$2=="VALIDSIG"{print $NF}' "$WORK/status" | grep -qx "$TOR_SIGNING_KEY_FPR" \
  || { echo "$SUMS is not signed by $TOR_SIGNING_KEY_FPR" >&2; exit 1; }

want=$(awk -v f="$FILE" '$2==f || $2=="*"f {print $1}' "$WORK/$SUMS")
[ -n "$want" ] || { echo "$FILE is not in the signed list" >&2; exit 1; }
got=$( (sha256sum "$WORK/$FILE" 2>/dev/null || shasum -a 256 "$WORK/$FILE") | awk '{print $1}')
[ "$want" = "$got" ] || { echo "$FILE sha256 $got, signed list says $want" >&2; exit 1; }

mkdir -p "$WORK/x" "$OUT"
tar -xzf "$WORK/$FILE" -C "$WORK/x"
[ -d "$WORK/x/tor" ] || { echo "unexpected bundle layout" >&2; exit 1; }
# The program and its libraries; pluggable transports are left out (bridges are an advanced,
# user-configured case). GeoIP files let Tor pick relays sensibly.
find "$WORK/x/tor" -maxdepth 1 -type f -exec cp -p {} "$OUT/" \;
for g in geoip geoip6; do [ -f "$WORK/x/data/$g" ] && cp -p "$WORK/x/data/$g" "$OUT/"; done
prog=tor; [ "$PLATFORM" = windows-x86_64 ] && prog=tor.exe
[ -f "$OUT/$prog" ] || { echo "no $prog in bundle" >&2; exit 1; }
chmod +x "$OUT/$prog"
printf 'Tor Expert Bundle %s %s\nsha256 %s\nsigned by %s\n' "$VERSION" "$PLATFORM" "$got" "$TOR_SIGNING_KEY_FPR" > "$OUT/VERSION.txt"
echo "Tor $VERSION $PLATFORM verified -> $OUT"
