#!/usr/bin/env bash
# Build the exact source trees the audit scans: each upstream project at its pinned commit with
# Cairnport's patches applied in number order. Nothing is built or run here.
#
#   audit/prepare-sources.sh WORKDIR [BRANCH]
#
# BRANCH (optional) is the Cairnport branch whose patches to check, e.g. security-hardening.
# It is checked out from this clone's origin into WORKDIR/cairnport-code. Without it, the
# patches in this checkout are used.
#
# Result:
#   WORKDIR/haveno        Haveno v1.13.0 + patches/haveno (exchange)
#   WORKDIR/monero-java   monero-java 6cdb4efd + patches/monero-java
#   WORKDIR/veylorah      Veylorah (the commit the branch's installer workflow pins; 56207ef today)
#                         + patches/veylorah-fcmp (VEY node + wallet-rpc)
#   WORKDIR/swap/core     eigenwallet 93839a2 + swap/patches/eigenwallet (BTC<->VEY swaps + Portwallet)
#   WORKDIR/swap-xmr/core same, plus swap/patches/eigenwallet-xmr (BTC<->XMR swaps)
set -euo pipefail
W=$(mkdir -p "${1:?usage: prepare-sources.sh WORKDIR [BRANCH]}" && cd "$1" && pwd)
KIT=$(cd "$(dirname "$0")/.." && pwd)
R=$KIT
if [[ -n ${2:-} ]]; then
  echo "== Cairnport code: branch $2"
  git -C "$KIT" fetch -q origin "+refs/heads/$2:refs/remotes/origin/$2"
  if [[ -d $W/cairnport-code ]]; then
    git -C "$W/cairnport-code" -c advice.detachedHead=false checkout -q --detach "origin/$2"
  else
    git -C "$KIT" worktree add -q --detach "$W/cairnport-code" "origin/$2"
  fi
  R=$W/cairnport-code
fi
GIT_ID=(-c user.name=cairnport-audit -c user.email=audit@cairnport.invalid)

fetch() { # repo commit-or-tag dir
  if [[ -d $3/.git ]]; then echo "keep existing $3 (delete it to refetch)"; return 1; fi
  git init -q "$3"
  git -C "$3" fetch -q --depth 1 "$1" "$2"
  git -C "$3" -c advice.detachedHead=false checkout -q FETCH_HEAD
}

echo "== Haveno v1.13.0 + $(ls "$R"/patches/haveno/0*.patch | wc -l) patches"
if fetch https://github.com/haveno-dex/haveno refs/tags/v1.13.0 "$W/haveno"; then
  [[ $(git -C "$W/haveno" rev-parse HEAD) == 6af6f0bd* ]] || { echo "Haveno v1.13.0 is not 6af6f0bd" >&2; exit 1; }
  git -C "$W/haveno" "${GIT_ID[@]}" am -q --committer-date-is-author-date "$R"/patches/haveno/0*.patch
fi

echo "== monero-java 6cdb4efd + patches/monero-java"
if fetch https://github.com/woodser/monero-java 6cdb4efd12ac8c978008345cbad4f961533bc890 "$W/monero-java"; then
  for p in "$R"/patches/monero-java/0*.patch; do git -C "$W/monero-java" apply "$p"; done
fi

# The Veylorah commit the checked code builds on: the one its installer workflow pins (one place to
# change), so the scan never runs on an older VEY tree than the one shipped.
VEY_COMMIT=$(sed -n 's/^ *VEYLORAH_COMMIT: *\([0-9a-f]\{40\}\).*/\1/p' "$R/.github/workflows/portwallet-installers.yml" | head -1)
VEY_COMMIT=${VEY_COMMIT:-56207ef217bfeb130a64c80162cc3ad2fbf3268a}
echo "== Veylorah ${VEY_COMMIT:0:7} + patches/veylorah-fcmp"
if fetch https://github.com/Veylorahlab/veylorah "$VEY_COMMIT" "$W/veylorah"; then
  for p in "$R"/patches/veylorah-fcmp/0*.patch; do (cd "$W/veylorah" && patch -p1 --forward --batch --fuzz=0 -s < "$p"); done
elif [[ $(git -C "$W/veylorah" rev-parse HEAD) != "$VEY_COMMIT" ]]; then
  echo "$W/veylorah is not Veylorah ${VEY_COMMIT:0:7}: delete it and run again" >&2; exit 1
fi

echo "== eigenwallet (swaps + Portwallet)"
if [[ ! -d $W/swap/core/.git ]]; then bash "$R/swap/portwallet/prepare-tree.sh" "$W/swap"; else echo "keep existing $W/swap/core"; fi

echo "== eigenwallet XMR variant (eigenwallet 0001-0013 + eigenwallet-xmr, as swap/README.md builds it)"
if [[ ! -d $W/swap-xmr/core/.git ]]; then
  mkdir -p "$W/swap-xmr"
  git clone -q "$W/swap/core" "$W/swap-xmr/core"
  # first line = the upstream base, line 14 = after patch 0013
  git -C "$W/swap-xmr/core" -c advice.detachedHead=false checkout -q "$(git -C "$W/swap/core" rev-list --reverse HEAD | sed -n 14p)"
  git -C "$W/swap-xmr/core" log -1 --format=%s | grep -q "Tor mode by default" || { echo "XMR base is not eigenwallet patch 0013" >&2; exit 1; }
  ln -sfn "$W/swap/arti" "$W/swap-xmr/arti"
  git -C "$W/swap-xmr/core" "${GIT_ID[@]}" am -q --committer-date-is-author-date "$R"/swap/patches/eigenwallet-xmr/0*.patch
fi

cat > "$W/SOURCES.txt" <<TXT
Prepared $(date -u +%FT%TZ) from cairnport-exchange ${2:-this checkout} $(git -C "$R" rev-parse --short HEAD)
haveno       $(git -C "$W/haveno" rev-parse --short HEAD)  (v1.13.0 + $(ls "$R"/patches/haveno/0*.patch | wc -l) patches)
monero-java  6cdb4efd + $(ls "$R"/patches/monero-java/0*.patch | wc -l) patches
veylorah     ${VEY_COMMIT:0:7} + $(ls "$R"/patches/veylorah-fcmp/0*.patch | wc -l) patches
swap         $(git -C "$W/swap/core" rev-parse --short HEAD)  (eigenwallet 93839a2 + $(ls "$R"/swap/patches/eigenwallet/0*.patch | wc -l) patches)
swap-xmr     $(git -C "$W/swap-xmr/core" rev-parse --short HEAD)  (eigenwallet 0001-0013 + $(ls "$R"/swap/patches/eigenwallet-xmr/0*.patch | wc -l) XMR patches)
TXT
cat "$W/SOURCES.txt"
