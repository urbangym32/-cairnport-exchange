#!/usr/bin/env bash
# Offline checks of scripts/build-tor-binary.sh with local fixtures: a throwaway signing key, fake Tor Expert
# Bundles and signed checksum lists. Checks that good input builds reproducible jars in netlayer's layout, and that
# every kind of bad input stops the build. Nothing is downloaded.
#
#   tests/tor-binary/test-build-tor-binary.sh [OUT_M2]   (OUT_M2: also keep the fixture jars there)
set -uo pipefail
REPO=$(cd "$(dirname "$0")/../.." && pwd)
SCRIPT=$REPO/scripts/build-tor-binary.sh
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok() { echo "PASS $1"; pass=$((pass + 1)); }
ko() { echo "FAIL $1"; fail=$((fail + 1)); }

# --- fixtures -------------------------------------------------------------------------------------------------
export GNUPGHOME=$T/signer; mkdir -m 700 "$GNUPGHOME"
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-gen-key 'Fixture Signer <fixture@localhost>' ed25519 sign never 2>/dev/null
FPR=$(gpg --batch --with-colons --list-keys | awk -F: '$1=="fpr"{print $10; exit}')
gpg --batch --armor --export "$FPR" > "$T/signer.asc"
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-gen-key 'Other Signer <other@localhost>' ed25519 sign never 2>/dev/null
OTHER=$(gpg --batch --with-colons --list-keys other@localhost | awk -F: '$1=="fpr"{print $10; exit}')

mkbundle() { # dir tbv platform
  local d=$T/src/$2-$3; mkdir -p "$d/tor" "$d/data"
  local exe=tor; [[ $3 == windows-* ]] && exe=tor.exe
  printf '\x7fELF fake tor %s (on Tor 0.4.9.17 1234abcd) end\n' "$3" > "$d/tor/$exe"; chmod 755 "$d/tor/$exe"
  printf 'lib %s\n' "$3" > "$d/tor/libevent-2.1.7.so"; chmod 644 "$d/tor/libevent-2.1.7.so"
  mkdir -p "$d/tor/pluggable_transports"; printf 'pt\n' > "$d/tor/pluggable_transports/README"
  printf 'geoip %s\n' "$3" > "$d/data/geoip"; printf 'geoip6 %s\n' "$3" > "$d/data/geoip6"
  mkdir -p "$1/$2"; tar -czf "$1/$2/tor-expert-bundle-$3-$2.tar.gz" -C "$d" tor data
}
sign_dir() { # dir tbv [key [gpg options...]]
  local dir=$1 tbv=$2 key=${3:-$FPR}; shift 2; [[ $# -gt 0 ]] && shift
  (cd "$dir/$tbv" && sha256sum tor-expert-bundle-*.tar.gz > sha256sums-signed-build.txt)
  rm -f "$dir/$tbv/sha256sums-signed-build.txt.asc"
  gpg --batch --quiet "$@" --armor --local-user "$key" --detach-sign -o "$dir/$tbv/sha256sums-signed-build.txt.asc" "$dir/$tbv/sha256sums-signed-build.txt" 2>/dev/null
}
D=$T/dist
for p in linux-x86_64 linux-aarch64 macos-x86_64 macos-aarch64 windows-i686; do mkbundle "$D" 16.0.3 $p; done
mkbundle "$D" 15.0.26 linux-i686
sign_dir "$D" 16.0.3; sign_dir "$D" 15.0.26
cat "$D"/16.0.3/sha256sums-signed-build.txt "$D"/15.0.26/sha256sums-signed-build.txt > "$T/pins"

run() { # dist out work [extra env...]
  local dist=$1 out=$2 work=$3; shift 3
  env -u GNUPGHOME TOR_LOCAL_DIR="$dist" TOR_SIGNING_KEY_FILE="$T/signer.asc" TOR_SIGNING_KEY_FPR="$FPR" \
    TOR_BINARY_PINS="$T/pins" "$@" bash "$SCRIPT" "${PREFIX[@]}" "$out" "$work" > "$work.log" 2>&1
}
V=c83cd021c79c9249eb24811174fdabf3ded9daf0
PREFIX=()
G=com/github/haveno-dex/tor-binary

# --- good input -----------------------------------------------------------------------------------------------
if run "$D" "$T/m2a" "$T/wa"; then ok "verified fixtures build"; else ko "verified fixtures build"; cat "$T/wa.log"; fi
run "$D" "$T/m2b" "$T/wb" || ko "second build"
if cmp -s "$T/wa/TOR-BINARY-SHA256SUMS" "$T/wb/TOR-BINARY-SHA256SUMS" && [[ $(wc -l < "$T/wa/TOR-BINARY-SHA256SUMS") == 7 ]]; then
  ok "two builds give the same 7 jars (reproducible)"; else ko "reproducible jars"; fi
J=$T/m2a/$G/tor-binary-linux64/$V/tor-binary-linux64-$V.jar
python3 -I - "$J" "$T/m2a/$G/tor-binary-windows/$V/tor-binary-windows-$V.jar" "$T/m2a/$G/tor-binary-geoip/$V/tor-binary-geoip-$V.jar" <<'PY' && ok "jar layout matches netlayer (tor.tar.xz, pom.properties, geoip, no placeholder)" || ko "jar layout"
import sys, zipfile, tarfile, io, lzma
lin, win, geo = sys.argv[1:]
z = zipfile.ZipFile(lin); names = z.namelist()
assert names[0] == "META-INF/" and names[1] == "META-INF/MANIFEST.MF", names[:2]
assert "META-INF/CAIRNPORT-PLACEHOLDER.txt" not in names
props = z.read("META-INF/maven/com.github.haveno-dex.tor-binary/tor-binary-linux64/pom.properties").decode()
assert "version=0.4.9.17" in props, props
t = tarfile.open(fileobj=io.BytesIO(lzma.decompress(z.read("native/linux/x64/tor.tar.xz"))))
m = {x.name: x for x in t.getmembers()}
assert m["./tor"].mode == 0o755 and m["./libevent-2.1.7.so"].mode == 0o644, m
assert "./pluggable_transports/README" in m and all(not (x.issym() or x.islnk()) for x in m.values())
assert b"(on Tor 0.4.9.17 " in t.extractfile("./tor").read()
assert "TEST BUILD" in z.read("META-INF/CAIRNPORT-TOR-BINARY.txt").decode()
zw = zipfile.ZipFile(win)
tw = tarfile.open(fileobj=io.BytesIO(lzma.decompress(zw.read("native/windows/x86/tor.tar.xz"))))
assert "./tor.exe" in tw.getnames()
zg = zipfile.ZipFile(geo)
assert zg.read("geoip") == b"geoip linux-x86_64\n" and zg.read("geoip6") == b"geoip6 linux-x86_64\n"
PY
grep -q "WARNING: TEST BUILD" "$T/wa.log" && ok "test key override is flagged" || ko "test key override is flagged"
[[ -f $T/m2a/$G/tor-binary-macos-aarch64/$V/tor-binary-macos-aarch64-$V.pom ]] && ok "poms written" || ko "poms written"
grep -q '^liblzma ' "$T/wa/TOR-BINARY-TOOLS.txt" 2>/dev/null && grep -q '^python ' "$T/wa/TOR-BINARY-TOOLS.txt" \
  && ok "tool versions recorded beside the hashes" || ko "tool versions recorded"

# --- bad input must stop the build ----------------------------------------------------------------------------
bad() { # name dist [env...]
  local name=$1 dist=$2; shift 2
  rm -rf "$T/wbad" "$T/m2bad"
  if run "$dist" "$T/m2bad" "$T/wbad" "$@"; then ko "refuses: $name"; cat "$T/wbad.log"; else ok "refuses: $name ($(tail -2 "$T/wbad.log" | tr "\n" " "))"; fi
}
copy() { rm -rf "${T:?}/${1:?}"; cp -r "$D" "$T/$1"; echo "$T/$1"; }

d=$(copy tampered); printf 'x' >> "$d/16.0.3/tor-expert-bundle-macos-x86_64-16.0.3.tar.gz"
bad "bundle changed after signing" "$d"

d=$(copy resigned); printf 'x' >> "$d/16.0.3/tor-expert-bundle-macos-x86_64-16.0.3.tar.gz"; GNUPGHOME=$T/signer sign_dir "$d" 16.0.3
bad "bundle that differs from the pin (even if signed)" "$d"

d=$(copy otherkey); GNUPGHOME=$T/signer sign_dir "$d" 16.0.3 "$OTHER"
gpg --batch --armor --export "$FPR" "$OTHER" > "$T/both.asc"
bad "list signed by another key" "$d" TOR_SIGNING_KEY_FILE="$T/both.asc"

d=$(copy clearsigned); rm "$d/16.0.3/sha256sums-signed-build.txt.asc"
gpg --batch --quiet --armor --local-user "$FPR" --clearsign -o "$d/16.0.3/sha256sums-signed-build.txt.asc" "$d/16.0.3/sha256sums-signed-build.txt"
bad "clearsigned (not detached) signature" "$d"

d=$(copy unsigned); printf '%s  %s\n' "$(sha256sum "$D/16.0.3/tor-expert-bundle-linux-x86_64-16.0.3.tar.gz" | cut -c1-64)" evil.tar.gz >> "$d/16.0.3/sha256sums-signed-build.txt"
bad "checksum list changed after signing" "$d"

d=$(copy notlisted); sed -i '/linux-aarch64/d' "$d/16.0.3/sha256sums-signed-build.txt"; rm "$d/16.0.3/sha256sums-signed-build.txt.asc"
gpg --batch --quiet --armor --local-user "$FPR" --detach-sign -o "$d/16.0.3/sha256sums-signed-build.txt.asc" "$d/16.0.3/sha256sums-signed-build.txt"
bad "bundle missing from the signed list" "$d"

bad "signing key not available" "$D" TOR_SIGNING_KEY_FPR=0000000000000000000000000000000000000000

d=$(copy symlink); s=$T/src/sym; rm -rf "$s"; cp -r "$T/src/16.0.3-linux-x86_64" "$s"; ln -s tor "$s/tor/tor-link"
tar -czf "$d/16.0.3/tor-expert-bundle-linux-x86_64-16.0.3.tar.gz" -C "$s" tor data; GNUPGHOME=$T/signer sign_dir "$d" 16.0.3
cat "$d"/16.0.3/sha256sums-signed-build.txt "$d"/15.0.26/sha256sums-signed-build.txt > "$T/pins-sym"
bad "link inside a bundle" "$d" TOR_BINARY_PINS="$T/pins-sym"

d=$(copy noexe); s=$T/src/noexe; rm -rf "$s"; cp -r "$T/src/16.0.3-macos-aarch64" "$s"; rm "$s/tor/tor"
tar -czf "$d/16.0.3/tor-expert-bundle-macos-aarch64-16.0.3.tar.gz" -C "$s" tor data; GNUPGHOME=$T/signer sign_dir "$d" 16.0.3
cat "$d"/16.0.3/sha256sums-signed-build.txt "$d"/15.0.26/sha256sums-signed-build.txt > "$T/pins-noexe"
bad "bundle without the tor program" "$d" TOR_BINARY_PINS="$T/pins-noexe"

# Signing (sub)key state (shared check scripts/lib/verify-tor-sig.sh, same as fetch-tor.sh): a key with an expired
# old signing subkey whose current subkey signs is accepted; a revoked signing subkey, an expired signing subkey and
# an expired primary key are refused.
export GNUPGHOME=$T/signer
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --faked-system-time 20190101T000000 --quick-gen-key 'Rotating <rot@localhost>' ed25519 cert never 2>/dev/null
ROT=$(gpg --batch --with-colons --list-keys rot@localhost | awk -F: '$1=="fpr"{print $10; exit}')
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --faked-system-time 20190101T000000 --quick-add-key "$ROT" ed25519 sign 2021-01-01 2>/dev/null
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-add-key "$ROT" ed25519 sign never 2>/dev/null
ROTSUBS=$(gpg --batch --with-colons --list-keys rot@localhost | awk -F: '$1=="sub"{getline; print $10}')
OLDSUB=$(sed -n 1p <<<"$ROTSUBS"); CURSUB=$(sed -n 2p <<<"$ROTSUBS")
gpg --batch --armor --export "$ROT" > "$T/rot.asc"
d=$(copy rotated); sign_dir "$d" 16.0.3 "$CURSUB!"; sign_dir "$d" 15.0.26 "$CURSUB!"
rm -rf "$T/wrot" "$T/m2rot"
if run "$d" "$T/m2rot" "$T/wrot" TOR_SIGNING_KEY_FILE="$T/rot.asc" TOR_SIGNING_KEY_FPR="$ROT"; then
  ok "expired old subkey, list signed by the current subkey: accepted"; else ko "expired old subkey + current subkey"; cat "$T/wrot.log"; fi
d=$(copy oldsub); sign_dir "$d" 16.0.3 "$OLDSUB!" --faked-system-time 20200101T000000; sign_dir "$d" 15.0.26 "$OLDSUB!" --faked-system-time 20200101T000000
bad "list signed by a signing subkey that has expired" "$d" TOR_SIGNING_KEY_FILE="$T/rot.asc" TOR_SIGNING_KEY_FPR="$ROT"
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-gen-key 'Revoking <rev@localhost>' ed25519 cert never 2>/dev/null
REV=$(gpg --batch --with-colons --list-keys rev@localhost | awk -F: '$1=="fpr"{print $10; exit}')
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-add-key "$REV" ed25519 sign never 2>/dev/null
REVSUB=$(gpg --batch --with-colons --list-keys rev@localhost | awk -F: '$1=="sub"{getline; print $10; exit}')
d=$(copy revoked); sign_dir "$d" 16.0.3 "$REVSUB!"; sign_dir "$d" 15.0.26 "$REVSUB!"
printf 'key 1\nrevkey\ny\n0\n\ny\nsave\n' | gpg --batch --yes --quiet --pinentry-mode loopback --passphrase '' --command-fd 0 --edit-key "$REV" 2>/dev/null
gpg --batch --armor --export "$REV" > "$T/rev.asc"
bad "list signed by a revoked signing subkey" "$d" TOR_SIGNING_KEY_FILE="$T/rev.asc" TOR_SIGNING_KEY_FPR="$REV"
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --faked-system-time 20200101T000000 --quick-gen-key 'Expired <exp@localhost>' ed25519 sign 2021-01-01 2>/dev/null
EXPK=$(gpg --batch --with-colons --list-keys exp@localhost | awk -F: '$1=="fpr"{print $10; exit}')
d=$(copy expired); sign_dir "$d" 16.0.3 "$EXPK" --faked-system-time 20200601T000000; sign_dir "$d" 15.0.26 "$EXPK" --faked-system-time 20200601T000000
gpg --batch --armor --export "$EXPK" > "$T/exp.asc"
bad "list signed by an expired key" "$d" TOR_SIGNING_KEY_FILE="$T/exp.asc" TOR_SIGNING_KEY_FPR="$EXPK"
unset GNUPGHOME

d=$(copy dotpath)
python3 -I - "$T/src/16.0.3-linux-x86_64" "$d/16.0.3/tor-expert-bundle-linux-x86_64-16.0.3.tar.gz" <<'PY'
import sys, tarfile
src, out = sys.argv[1:]
with tarfile.open(out, "w:gz") as t:
    t.add(src + "/tor", "tor"); t.add(src + "/data", "data")
    t.add(src + "/tor/libevent-2.1.7.so", "tor/./libevent-2.1.7.so")  # a second name for the same file
PY
GNUPGHOME=$T/signer sign_dir "$d" 16.0.3
cat "$d"/16.0.3/sha256sums-signed-build.txt "$d"/15.0.26/sha256sums-signed-build.txt > "$T/pins-dot"
bad "'./' path component inside a bundle" "$d" TOR_BINARY_PINS="$T/pins-dot"

bad "plain http mirror" "$D" TOR_DIST=http://dist.torproject.org/torbrowser

# --- pinning ----------------------------------------------------------------------------------------------------
mkdir -p "$T/hv/gradle"
{ echo '<components>'
  for a in geoip linux-aarch64 linux32 linux64 macos macos-aarch64 windows; do
    printf '<component group="com.github.haveno-dex.tor-binary" name="tor-binary-%s" version="%s">\n   <artifact name="tor-binary-%s-%s.jar">\n      <sha256 value="%064d" origin="placeholder"/>\n   </artifact>\n</component>\n' $a $V $a $V 0
  done; echo '</components>'; } > "$T/hv/gradle/verification-metadata.xml"
rm -rf "$T/wpin"; PREFIX=(--pin "$T/hv"); if run "$D" "$T/m2pin" "$T/wpin"; then ko "refuses to pin a test build"; else ok "refuses to pin a test build"; fi
PREFIX=()
python3 -I "$REPO/scripts/pin-tor-binary.py" "$T/hv/gradle/verification-metadata.xml" "$T/wa/TOR-BINARY-SHA256SUMS" > /dev/null
python3 -I "$REPO/scripts/pin-tor-binary.py" "$T/hv/gradle/verification-metadata.xml" "$T/wa/TOR-BINARY-SHA256SUMS" > /dev/null
n=$(grep -c also-trust "$T/hv/gradle/verification-metadata.xml"); placeholders=$(grep -c 'value="0\{64\}"' "$T/hv/gradle/verification-metadata.xml")
if [[ $n == 7 && $placeholders == 7 ]] && python3 -I -c 'import sys,xml.dom.minidom as m; m.parse(sys.argv[1])' "$T/hv/gradle/verification-metadata.xml" \
   && grep -q "also-trust value=\"$(head -c 64 "$T/wa/TOR-BINARY-SHA256SUMS")\"" "$T/hv/gradle/verification-metadata.xml"; then
  ok "pin adds each jar hash once, keeps the placeholder hash, stays valid XML"; else ko "pinning"; cat "$T/hv/gradle/verification-metadata.xml"; fi

if [[ -n ${1:-} ]]; then mkdir -p "$1" && cp -r "$T/m2a/." "$1/" && echo "fixture jars copied to $1"; fi
echo "tor-binary build checks: $pass passed, $fail failed"
[[ $fail == 0 ]]
