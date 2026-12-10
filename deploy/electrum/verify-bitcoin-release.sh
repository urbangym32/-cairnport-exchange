#!/bin/sh
# Prints the sha256 of bitcoin-<version>-x86_64-linux-gnu.tar.gz to pin in Dockerfile.bitcoind, but only when
# at least MIN_SIGNERS distinct builder keys in guix.sigs signed the same hash, each with a key whose fingerprint is listed below
# (red-team E9, gap G-E9). Run it on the operator's own machine; it needs git and gpg, and writes only to a
# temporary folder. Review any change to the fingerprint list like a code change.
#   ./verify-bitcoin-release.sh 30.2
set -eu
VERSION="${1:?usage: $0 <bitcoin core version>}"
MIN_SIGNERS="${MIN_SIGNERS:-5}"
# Builder signing keys (guix.sigs builder-keys/), checked on 10 Dec 2026 against guix.sigs 15aa366609653998c5254acc697cf04c373ed8c5.
FPRS="
982A193E3CE0EED535E09023188CBB2648416AD5 0xb10c
9EDAFF80E080659604F4A76B2EBB056FD847F8A7 Emzy
ED9BDF7AD6A55E232E84524257FF9BDBCC301009 Sjors
A8FC55F3B04BA3146F3492E79303B33A305224CB TheCharlatan
152812300785C96444D3334D17565732E08E5E41 achow101
0AD83877C1F0CD1EE9BD660AD7CC770B81FD22A8 benthecarman
E777299FC265DD04793070EB944D35F9AC3DB76A fanquake
F4FC70F07310028424EFC20A8E4256593F177720 guggero
D1DBF2C4B96F2DEBF4C16654410108112E7EA81F hebasto
E9F76FD7F0B66653A7D893990E3908F364989888 ismaelsadeeq
71A3B16735405025D447E8F274810B012346C9A6 laanwj
E86AE73439625BBEE306AAE6B66D427F873CB1A3 m3dwards
A01783C082652969B9C492B5F9C5154E44D75DF8 maflcko
E61773CD6E01040E2F1BD78CE7E2984B6289C93A pinheadmz
6A8F9C266528E25AEB1D7731C2371D91CB716EA7 theStack
"
case "$VERSION" in *[!0-9.]*|'') echo "bad version: $VERSION" >&2; exit 1;; esac
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
export GNUPGHOME="$T/gnupg"; mkdir -m 700 "$GNUPGHOME"
git clone -q --depth 1 --filter=blob:none --sparse https://github.com/bitcoin-core/guix.sigs "$T/gs"
git -C "$T/gs" sparse-checkout set "$VERSION" builder-keys
echo "guix.sigs commit: $(git -C "$T/gs" rev-parse HEAD)"
gpg -q --batch --import "$T"/gs/builder-keys/*.gpg 2>/dev/null || true
FILE="bitcoin-$VERSION-x86_64-linux-gnu.tar.gz"
: > "$T/hashes"; : > "$T/fprs"
for d in "$T/gs/$VERSION"/*/; do
  b="$(basename "$d")"; s="$d/all.SHA256SUMS"
  [ -f "$s" ] && [ -f "$s.asc" ] || continue
  fpr="$(gpg --batch --status-fd 1 --verify "$s.asc" "$s" 2>/dev/null | awk '$2=="VALIDSIG"{print $NF; exit}')"
  [ -n "$fpr" ] || { echo "skip $b: no valid signature"; continue; }
  echo "$FPRS" | grep -q "^$fpr " || { echo "skip $b: key $fpr is not in the pinned list"; continue; }
  h="$(awk -v f="$FILE" '$2==f{print $1}' "$s")"
  [ -n "$h" ] || { echo "skip $b: no line for $FILE"; continue; }
  echo "ok   $b ($fpr): $h"; echo "$h" >> "$T/hashes"; echo "$fpr" >> "$T/fprs"
done
n="$(sort -u "$T/hashes" | wc -l)"
[ "$n" -eq 1 ] || { echo "builders disagree or none signed ($n different hashes): do not pin" >&2; exit 1; }
# review R6-12: count distinct signing keys, not builder folders (one key signing two folders counts once)
c="$(sort -u "$T/fprs" | wc -l)"
[ "$c" -ge "$MIN_SIGNERS" ] || { echo "only $c distinct pinned builder keys signed; need $MIN_SIGNERS" >&2; exit 1; }
echo "PIN: BITCOIN_VERSION=$VERSION BITCOIN_SHA256=$(head -1 "$T/hashes") ($c distinct builder keys)"
