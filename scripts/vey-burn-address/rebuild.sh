#!/usr/bin/env bash
# Rebuild Cairnport's VEY mainnet burn address from public labels, using the VEY source's own curve code.
#   scripts/vey-burn-address/rebuild.sh /path/to/veylorah-source
# Prints the address; it must equal HavenoUtils.getBurnAddress() for VEY_MAINNET (Haveno patch 0229).
set -euo pipefail
VEY=${1:?usage: rebuild.sh /path/to/veylorah-source (e.g. Veylorahlab/veylorah at 481e659)}
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d)
mkdir -p "$WORK/stub/sodium"
# crypto-ops.c only needs these two from libsodium and epee; keep the build to plain C
printf '%s\n' 'static inline int crypto_verify_32(const unsigned char *x, const unsigned char *y)' \
  '{ unsigned d = 0; for (int i = 0; i < 32; i++) d |= x[i] ^ y[i]; return (1 & ((d - 1) >> 8)) - 1; }' \
  > "$WORK/stub/sodium/crypto_verify_32.h"
printf '%s\n' '#pragma once' '#define PUSH_WARNINGS' '#define POP_WARNINGS' '#define DISABLE_VS_WARNINGS(w)' \
  '#define DISABLE_GCC_WARNING(w)' '#define DISABLE_CLANG_WARNING(w)' '#define DISABLE_GCC_AND_CLANG_WARNING(w)' \
  > "$WORK/stub/warnings.h"
C="$VEY/src/crypto"
cc -O1 -I"$WORK/stub" -I"$C" -I"$VEY/src/common" -I"$VEY/contrib/epee/include" \
  "$HERE/burn.c" "$C/crypto-ops.c" "$C/crypto-ops-data.c" "$C/keccak.c" -o "$WORK/burn"
[[ $("$WORK/burn" -k "") == c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470 ]] || { echo "keccak self-test failed" >&2; exit 1; }
SPEND=$("$WORK/burn" "Cairnport VEY_MAINNET burn address spend key")
VIEW=$("$WORK/burn" "Cairnport VEY_MAINNET burn address view key")
echo "spend key: $SPEND" >&2
echo "view key:  $VIEW" >&2
python3 -I "$HERE/address.py" "$WORK/burn" make 124 "$SPEND" "$VIEW"  # 124 = VEY mainnet address prefix
