#!/usr/bin/env bash
# Reproducible-build check: two builds of the same release tag must be byte-identical.
# Build the installers twice (two workflow runs, or two different machines), then:
#
#   audit/compare-builds.sh BUILD_A_DIR BUILD_B_DIR [OUTDIR]
#
# PASS: every file has the same SHA-256 in both. FAIL: diffoscope writes an HTML report per
# differing file showing exactly what differs (timestamps, paths, ordering ...).
set -uo pipefail
A=$(cd "${1:?usage: compare-builds.sh A B [OUT]}" && pwd); B=$(cd "${2:?}" && pwd)
OUT=${3:-repro-$(date -u +%Y%m%d-%H%M%S)}; mkdir -p "$OUT"
(cd "$A" && find . -type f -print0 | sort -z | xargs -0 --no-run-if-empty sha256sum) > "$OUT/A.sha256"
(cd "$B" && find . -type f -print0 | sort -z | xargs -0 --no-run-if-empty sha256sum) > "$OUT/B.sha256"
if [[ ! -s $OUT/A.sha256 || ! -s $OUT/B.sha256 ]]; then
  echo "FAIL: a build folder is empty; put the installers from each build in its folder"; exit 1
fi
if diff -u "$OUT/A.sha256" "$OUT/B.sha256" > "$OUT/hash-diff.txt"; then
  echo "PASS: $(wc -l < "$OUT/A.sha256") files identical"; exit 0
fi
echo "FAIL: builds differ:"; grep '^[-+][0-9a-f]' "$OUT/hash-diff.txt" | awk '{print $2}' | sort -u | while read -r f; do
  echo "  $f"
  [[ -f $A/$f && -f $B/$f ]] && diffoscope --html "$OUT/$(echo "$f" | tr '/' '_').html" "$A/$f" "$B/$f" > /dev/null 2>&1
done
echo "Reports: $OUT"; exit 1
