#!/usr/bin/env bash
# Build tree for Portwallet: eigenwallet core at the pinned commit with Cairnport's patches
# (swap/patches/eigenwallet, applied in order), plus the arti checkout the patched Cargo.toml
# expects beside it (../arti), and monero-oxide with the VEY address prefix patch
# (../monero-oxide-vey, swap/patches/monero-oxide).
#
#   prepare-tree.sh WORKDIR  -> WORKDIR/core (app tree), WORKDIR/arti, WORKDIR/monero-oxide-vey
# EIGENWALLET_REPO / ARTI_REPO / MONERO_OXIDE_REPO may point at local mirrors.
set -euo pipefail
W=${1:?workdir}
HERE=$(cd "$(dirname "$0")" && pwd)
PATCHES=$HERE/../patches/eigenwallet
EIGENWALLET_REPO=${EIGENWALLET_REPO:-https://github.com/eigenwallet/core}
EIGENWALLET_COMMIT=93839a2d2d3740048000c0651c0a461ea99d8c2b   # eigenwallet 5.1.0
ARTI_REPO=${ARTI_REPO:-https://github.com/eigenwallet/arti}
ARTI_COMMIT=0f225bdf51036f81eb0922c26ac8f50f373b7e1b         # branch downgraded_rusqlite_arti_2_7_0
MONERO_OXIDE_REPO=${MONERO_OXIDE_REPO:-https://github.com/kayabaNerve/monero-oxide}
MONERO_OXIDE_COMMIT=c8be5d3d1287669946a83fbfcb296ce2a8852e47

mkdir -p "$W"
fetch_commit() { # repo commit dir
  git init -q "$3"
  git -C "$3" fetch -q --depth 1 "$1" "$2" || git -C "$3" fetch -q "$1"
  git -C "$3" -c advice.detachedHead=false checkout -q "$2"
  [ "$(git -C "$3" rev-parse HEAD)" = "$2" ] || { echo "$3 is not at $2" >&2; exit 1; }
}
fetch_commit "$EIGENWALLET_REPO" "$EIGENWALLET_COMMIT" "$W/core"
fetch_commit "$ARTI_REPO" "$ARTI_COMMIT" "$W/arti"
fetch_commit "$MONERO_OXIDE_REPO" "$MONERO_OXIDE_COMMIT" "$W/monero-oxide-vey"
git -C "$W/monero-oxide-vey" apply "$HERE/../patches/monero-oxide/0001-vey-address-prefixes.patch"
git -C "$W/core" -c user.name=cairnport-build -c user.email=build@cairnport.invalid \
  am -q --committer-date-is-author-date "$PATCHES"/0*.patch
echo "Portwallet tree ready: $W/core ($(git -C "$W/core" rev-parse --short HEAD), $(ls "$PATCHES"/0*.patch | wc -l) patches)"
