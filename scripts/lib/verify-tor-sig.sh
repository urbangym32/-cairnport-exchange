# shellcheck shell=bash
# Shared check of a Tor Project detached signature, used by swap/portwallet/fetch-tor.sh and
# scripts/build-tor-binary.sh (sourced, not run).
#
#   verify_tor_sig SIG DATA PINNED_PRIMARY_FPR STATUS_FILE
#
# Uses the keyring in $GNUPGHOME. Returns 0 only if:
#   - SIG is a detached signature (no literal data, compressed or one-pass packets), and
#   - gpg --verify succeeds, and
#   - every signature in SIG (each NEWSIG block of gpg's status output) has GOODSIG and a VALIDSIG
#     whose primary-key fingerprint is PINNED_PRIMARY_FPR, and none of EXPKEYSIG, REVKEYSIG, EXPSIG,
#     BADSIG, ERRSIG or NO_PUBKEY, and
#   - the key that made it (the primary key or one of its subkeys, by the fingerprint in VALIDSIG)
#     is listed under the pinned primary key with signing capability, is neither revoked nor expired
#     (now), existed at the signature time and had not expired by then; the primary key itself is
#     neither revoked nor expired; the signature itself has not expired.
# Key-level status lines such as KEYEXPIRED or KEYREVOKED are not used: gpg prints them for any
# expired or revoked subkey of the signer's key, including old subkeys that did not make this
# signature (the Tor Browser key rotates its signing subkeys).
# On failure, prints the reason to stderr.
verify_tor_sig() {
  local sig=$1 data=$2 want=$3 status=$4 keys now
  if gpg --batch --list-packets "$sig" 2>/dev/null | grep -qE '^:(literal data|compressed|onepass_sig) packet'; then
    echo "$sig is not a detached signature" >&2; return 1
  fi
  if ! gpg --batch --status-fd 3 --verify "$sig" "$data" 3>"$status" 2>/dev/null; then
    echo "signature check of $data failed" >&2; return 1
  fi
  keys=$status.keys
  gpg --batch --with-colons --fixed-list-mode --list-keys "$want" >"$keys" 2>/dev/null \
    || { echo "signing key $want is not in the keyring" >&2; return 1; }
  now=$(date +%s)
  awk -F: -v want="$want" -v now="$now" '
    # 1st file: the pinned key block, gpg --with-colons. Records the primary key and each subkey.
    FNR == NR {
      if ($1 == "pub" || $1 == "sub") { kind = $1; val = $2; cre = $6; kx = $7; cap = $12; next }
      if ($1 == "fpr" && kind != "") {
        if (kind == "pub") { inpin = ($10 == want); if (inpin) { pval = val; pexp = kx } }
        if (inpin) { kval[$10] = val; kcre[$10] = cre; kexp[$10] = kx; kcap[$10] = cap }
        kind = ""
      }
      next
    }
    # 2nd file: gpg --status-fd output (space separated), split into one block per signature.
    {
      m = split($0, a, " ")
      if (a[1] != "[GNUPG:]") next
      if (a[2] == "NEWSIG") { n++; next }
      if (n == 0) n = 1
      if (a[2] == "GOODSIG") good[n] = 1
      if (a[2] ~ /^(EXPKEYSIG|REVKEYSIG|EXPSIG|BADSIG|ERRSIG|NO_PUBKEY)$/) bad[n] = bad[n] " " a[2]
      if (a[2] == "VALIDSIG" && m >= 12) { vfpr[n] = a[3]; vts[n] = a[5]; vexp[n] = a[6]; vprim[n] = a[12] }
    }
    END {
      if (n == 0) { print "no signature in the status output" > "/dev/stderr"; exit 1 }
      if (!(want in kval)) { print "signing key " want " is not in the keyring" > "/dev/stderr"; exit 1 }
      if (pval ~ /^[rei]/ || (pexp != "" && pexp + 0 <= now)) { print "key " want " is revoked or expired" > "/dev/stderr"; exit 1 }
      for (i = 1; i <= n; i++) {
        if (bad[i] != "") { print "signature " i " refused:" bad[i] > "/dev/stderr"; exit 1 }
        if (!good[i] || vfpr[i] == "") { print "signature " i " is not a good signature" > "/dev/stderr"; exit 1 }
        if (vprim[i] != want) { print "signature " i " is not by " want " (primary " vprim[i] ")" > "/dev/stderr"; exit 1 }
        f = vfpr[i]
        if (!(f in kval)) { print "signing key " f " is not a key of " want > "/dev/stderr"; exit 1 }
        if (kcap[f] !~ /s/) { print "key " f " has no signing capability" > "/dev/stderr"; exit 1 }
        if (kval[f] ~ /^[rei]/) { print "signing key " f " is revoked, expired or invalid" > "/dev/stderr"; exit 1 }
        if (kexp[f] != "" && (kexp[f] + 0 <= now || kexp[f] + 0 <= vts[i] + 0)) { print "signing key " f " has expired" > "/dev/stderr"; exit 1 }
        if (kcre[f] + 0 > vts[i] + 0) { print "signature " i " is older than its signing key" > "/dev/stderr"; exit 1 }
        if (vexp[i] + 0 != 0 && vexp[i] + 0 <= now) { print "signature " i " has expired" > "/dev/stderr"; exit 1 }
      }
    }' "$keys" "$status"
}
