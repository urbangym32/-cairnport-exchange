#!/usr/bin/env bash
# Build the exchange app's real tor-binary artifacts (the Tor that netlayer starts) from the Tor Project's
# signed Tor Expert Bundles, and install them into a Maven repository under the coordinates netlayer asks for.
#
#   build-tor-binary.sh OUT_M2 [WORKDIR]
#
# OUT_M2 is normally <haveno>/.localnet/m2 (scripts/build-jitpack-deps.sh calls this with TOR_BINARY=real).
#
# Trust, for every bundle:
#   1. sha256sums-signed-build.txt of that Tor Browser release carries a good detached signature from the Tor
#      Browser signing key pinned below (GOODSIG and VALIDSIG with that primary fingerprint; a revoked or expired
#      signing (sub)key is refused, an expired old subkey that did not sign is not; scripts/lib/verify-tor-sig.sh),
#   2. the bundle's SHA-256 is the one in that signed list, and
#   3. it is also the one haveno-dex/tor-binary pins at TOR_BINARY_COMMIT (the jars upstream Haveno ships).
# Anything else stops the build. Mirrors are fine (TOR_DIST), the signature decides.
#
# The jars are repacked reproducibly (scripts/package-tor-binary.py): the same bundles give the same jar bytes on
# any machine with the same Python and liblzma versions (recorded in $WORK/TOR-BINARY-TOOLS.txt; the xz encoder
# output may change between liblzma releases), so their SHA-256 can be pinned in Haveno's
# gradle/verification-metadata.xml. After a build, the hashes are in $WORK/TOR-BINARY-SHA256SUMS; `--pin <haveno checkout>` adds them to that file (see docs/TOR.md).
#
# Environment (operators and tests; CI must never set these from untrusted inputs):
#   TOR_DIST, TOR_ARCHIVE   download bases (https only)
#   TOR_LOCAL_DIR           offline: files as $TOR_LOCAL_DIR/<tor browser version>/<file>, no download
#   TOR_SIGNING_KEY_FILE    armored public key to import instead of the WKD lookup
#   TOR_SIGNING_KEY_FPR     test only: another signing key (a warning is printed and written into the jars)
#   TOR_BINARY_PINS         test only: file of "<sha256> <bundle file>" lines replacing the pins below
set -euo pipefail
# The jars store file modes: a fixed umask keeps them the same for every user.
umask 022
PIN_HAVENO=""
if [[ ${1:-} == --pin ]]; then PIN_HAVENO=${2:?usage: build-tor-binary.sh --pin <haveno checkout> OUT_M2 [WORKDIR]}; shift 2; fi
OUT=${1:?usage: build-tor-binary.sh [--pin <haveno checkout>] OUT_M2 [WORKDIR]}
WORK=${2:-$(mktemp -d)}
HERE=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=SCRIPTDIR/lib/verify-tor-sig.sh
. "$HERE/lib/verify-tor-sig.sh"

# haveno-dex/tor-binary cdf6e6b = Tor Browser 16.0.4, tor 0.4.9.18 (netlayer 763c3ea)
TOR_BINARY_COMMIT=cdf6e6b86dabeb9fd504075f25414e5ff56022dc
TOR_DECLARED_VERSION=0.4.9.18
GROUP_PATH=com/github/haveno-dex/tor-binary
TOR_DIST=${TOR_DIST:-https://dist.torproject.org/torbrowser}
TOR_ARCHIVE=${TOR_ARCHIVE:-https://archive.torproject.org/tor-package-archive/torbrowser}
# Tor Browser Developers (signing key), https://support.torproject.org/tbb/how-to-verify-signature/
PINNED_FPR=EF6E286DDA85EA2A4BA7DE684E2C6E8793298290
TOR_SIGNING_KEY_FPR=${TOR_SIGNING_KEY_FPR:-$PINNED_FPR}

# artifact | Tor Browser version | expert bundle platform | resource in the jar
# linux32: Tor Browser 16.0 dropped linux i686, so it stays at the last 15.0 bundle, as upstream does
ARTIFACTS="
tor-binary-linux64|16.0.4|linux-x86_64|native/linux/x64/tor.tar.xz
tor-binary-linux-aarch64|16.0.4|linux-aarch64|native/linux/aarch64/tor.tar.xz
tor-binary-linux32|15.0.26|linux-i686|native/linux/x86/tor.tar.xz
tor-binary-macos|16.0.4|macos-x86_64|native/osx/x64/tor.tar.xz
tor-binary-macos-aarch64|16.0.4|macos-aarch64|native/osx/aarch64/tor.tar.xz
tor-binary-windows|16.0.4|windows-i686|native/windows/x86/tor.tar.xz
tor-binary-geoip|16.0.4|linux-x86_64|-
"
# SHA-256 of each bundle as haveno-dex/tor-binary pins it at TOR_BINARY_COMMIT (tor-binary-resources/checksums)
PINS="
a5ac5838df392c793e98170ff86b4de01d85e9ac11a6471e5c8b6b60c83fc6c7 tor-expert-bundle-linux-x86_64-16.0.4.tar.gz
e0d3c391e5e94a9052e2a88c3d37548923b6f4a1b6011645d399a0ee7932ce98 tor-expert-bundle-linux-aarch64-16.0.4.tar.gz
e3195aa30946de60b1a31ef584f2e8bc2623a99815f4a102a89257a01bef9a77 tor-expert-bundle-linux-i686-15.0.26.tar.gz
ef8d2b4e251b4649816caccac4b1006c0b44aa1d61ee7f08f3e10bb7724a6fd0 tor-expert-bundle-macos-x86_64-16.0.4.tar.gz
cad68d130daeaa24a10a6dd3c42174f5c20cbc0a91e84a9e0a88422fafebf0c8 tor-expert-bundle-macos-aarch64-16.0.4.tar.gz
321a3a27026edbf40d0576515ea0c133b9848e36dd0e4c0e3c318d1704ce9db9 tor-expert-bundle-windows-i686-16.0.4.tar.gz
"
WARN=""
if [[ $TOR_SIGNING_KEY_FPR != "$PINNED_FPR" ]]; then WARN="TEST BUILD: signing key $TOR_SIGNING_KEY_FPR is not the Tor Project's"; fi
if [[ -n ${TOR_BINARY_PINS:-} ]]; then PINS=$(cat "$TOR_BINARY_PINS"); WARN="${WARN:+$WARN; }TEST BUILD: bundle pins from $TOR_BINARY_PINS"; fi
[[ -n $WARN ]] && echo "build-tor-binary: WARNING: $WARN" >&2
[[ $TOR_DIST == https://* && $TOR_ARCHIVE == https://* ]] || { echo "build-tor-binary: TOR_DIST and TOR_ARCHIVE must be https" >&2; exit 2; }

mkdir -p "$WORK" "$OUT"
DL=$WORK/downloads; mkdir -p "$DL"
export GNUPGHOME="$WORK/gnupg"; rm -rf "$GNUPGHOME"; mkdir -m 700 "$GNUPGHOME"
if [[ -n ${TOR_SIGNING_KEY_FILE:-} ]]; then
  gpg --batch --quiet --import "$TOR_SIGNING_KEY_FILE"
else
  gpg --batch --quiet --auto-key-locate nodefault,wkd --locate-keys torbrowser@torproject.org >/dev/null
fi
gpg --batch --with-colons --list-keys | awk -F: '$1=="fpr"{print $10}' | grep -qx "$TOR_SIGNING_KEY_FPR" \
  || { echo "build-tor-binary: signing key $TOR_SIGNING_KEY_FPR not found" >&2; exit 1; }

fetch() { # tor-browser-version file
  local dst=$DL/$1/$2; mkdir -p "$DL/$1"
  [[ -s $dst ]] && return 0
  if [[ -n ${TOR_LOCAL_DIR:-} ]]; then cp "$TOR_LOCAL_DIR/$1/$2" "$dst"; return; fi
  curl -fsSL --proto '=https' --tlsv1.2 -o "$dst" "$TOR_DIST/$1/$2" \
    || curl -fsSL --proto '=https' --tlsv1.2 -o "$dst" "$TOR_ARCHIVE/$1/$2" \
    || { echo "build-tor-binary: cannot download $1/$2" >&2; rm -f "$dst"; exit 1; }
}

declare -A SIGNED_OK=()
verify_list() { # tor-browser-version: checks the signed checksum list once per release
  local v=$1 sums=$DL/$1/sha256sums-signed-build.txt
  [[ -n ${SIGNED_OK[$v]:-} ]] && return 0
  fetch "$v" sha256sums-signed-build.txt; fetch "$v" sha256sums-signed-build.txt.asc
  # detached signature, GOODSIG + VALIDSIG from the pinned primary key, signing (sub)key neither revoked nor expired
  verify_tor_sig "$sums.asc" "$sums" "$TOR_SIGNING_KEY_FPR" "$WORK/status-$v" \
    || { echo "build-tor-binary: $v/sha256sums-signed-build.txt: signature refused" >&2; exit 1; }
  SIGNED_OK[$v]=1
}

verify_bundle() { # tor-browser-version file -> prints sha256
  local v=$1 f=$2
  verify_list "$v"
  fetch "$v" "$f"
  local signed pinned got
  signed=$(awk -v f="$f" '$2==f || $2=="*"f {print $1}' "$DL/$v/sha256sums-signed-build.txt")
  [[ $signed =~ ^[0-9a-f]{64}$ ]] || { echo "build-tor-binary: $f is not (once) in the signed list of $v" >&2; exit 1; }
  pinned=$(awk -v f="$f" '$2==f {print $1}' <<<"$PINS")
  [[ $pinned =~ ^[0-9a-f]{64}$ ]] || { echo "build-tor-binary: no pin for $f" >&2; exit 1; }
  got=$( (sha256sum "$DL/$v/$f" 2>/dev/null || shasum -a 256 "$DL/$v/$f") | awk '{print $1}')
  [[ $got == "$signed" ]] || { echo "build-tor-binary: $f sha256 $got, the signed list says $signed" >&2; exit 1; }
  [[ $got == "$pinned" ]] || { echo "build-tor-binary: $f sha256 $got, haveno-dex/tor-binary $TOR_BINARY_COMMIT pins $pinned" >&2; exit 1; }
  echo "$got"
}

: > "$WORK/TOR-BINARY-SHA256SUMS"
while IFS='|' read -r artifact tbv platform resource; do
  [[ -n $artifact ]] || continue
  file=tor-expert-bundle-$platform-$tbv.tar.gz
  sum=$(verify_bundle "$tbv" "$file")
  dir=$OUT/$GROUP_PATH/$artifact/$TOR_BINARY_COMMIT; mkdir -p "$dir"
  jar=$dir/$artifact-$TOR_BINARY_COMMIT.jar
  prov="Tor Expert Bundle $file (Tor Browser $tbv), sha256 $sum, in sha256sums-signed-build.txt signed by $TOR_SIGNING_KEY_FPR; packed by Cairnport scripts/build-tor-binary.sh as haveno-dex/tor-binary $TOR_BINARY_COMMIT${WARN:+. $WARN}"
  python3 -I "$HERE/package-tor-binary.py" "$DL/$tbv/$file" "$artifact" "$resource" "$TOR_DECLARED_VERSION" "$prov" "$jar.tmp"
  mv "$jar.tmp" "$jar"
  cat > "$dir/$artifact-$TOR_BINARY_COMMIT.pom" <<POM
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>com.github.haveno-dex.tor-binary</groupId>
  <artifactId>$artifact</artifactId>
  <version>$TOR_BINARY_COMMIT</version>
  <packaging>jar</packaging>
</project>
POM
  echo "$( (sha256sum "$jar" 2>/dev/null || shasum -a 256 "$jar") | awk '{print $1}')  $artifact-$TOR_BINARY_COMMIT.jar" >> "$WORK/TOR-BINARY-SHA256SUMS"
  echo "build-tor-binary: $artifact <- $file (verified)"
done <<<"$ARTIFACTS"
cat "$WORK/TOR-BINARY-SHA256SUMS"
python3 -I "$HERE/package-tor-binary.py" --versions > "$WORK/TOR-BINARY-TOOLS.txt"
echo "build-tor-binary: built with $(tr '\n' ' ' < "$WORK/TOR-BINARY-TOOLS.txt")(jar hashes hold for these versions)"

if [[ -n $PIN_HAVENO ]]; then
  [[ -z $WARN ]] || { echo "build-tor-binary: refusing to pin a test build into $PIN_HAVENO" >&2; exit 1; }
  # Adds each jar's hash to its component in verification-metadata.xml (next to the placeholder hash, which only
  # the localhost test build uses), so Gradle accepts these jars.
  python3 -I "$HERE/pin-tor-binary.py" "$PIN_HAVENO/gradle/verification-metadata.xml" "$WORK/TOR-BINARY-SHA256SUMS"
fi
