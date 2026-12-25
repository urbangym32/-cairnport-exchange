#!/usr/bin/env bash
# Portwallet release notice (src-tauri release_notice.rs): make the ed25519 notice key and sign
# notices with it, with plain OpenSSL 3. Run on the offline/trusted machine that keeps the key.
#
#   scripts/release-notice.sh keygen KEYFILE
#       new private key (0600 PEM); prints the "key <hex>" line for
#       swap/portwallet/release-inputs/release-notice.txt
#   scripts/release-notice.sh sign KEYFILE VERSION PAGE [MESSAGE]
#       writes notice.json and notice.json.sig (signature hex) in the current folder; publish both
#       at the notice URL. sequence = issue time, so every new notice is higher; valid 60 days
#       (the app accepts at most 90). Sign a fresh one at least every 30 days.
#   scripts/release-notice.sh verify HEX NOTICE SIG
#       checks a notice and its signature against the public key hex.
set -euo pipefail
die() { echo "release-notice: $*" >&2; exit 1; }
pubhex() { openssl pkey -in "$1" -pubout -outform DER | tail -c 32 | od -An -tx1 -v | tr -d ' \n'; }

case "${1:-}" in
    keygen)
        [ -n "${2:-}" ] || die "usage: keygen KEYFILE"
        [ ! -e "$2" ] || die "$2 exists; not overwriting a key"
        (umask 077; openssl genpkey -algorithm ed25519 -out "$2")
        echo "Private key: $2 (back it up offline; never on a server)"
        echo "key $(pubhex "$2")" ;;
    sign)
        [ $# -ge 4 ] || die "usage: sign KEYFILE VERSION PAGE [MESSAGE]"
        [[ "$3" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]] || die "version like 5.1.0"
        [[ "$4" =~ ^https://|^http://[a-z2-7]{56}\.onion/ ]] || die "page must be https:// or http://<onion>/"
        now=$(date +%s)
        python3 -I -c 'import json,sys; v,p,m,n=sys.argv[1:5]; n=int(n)
sys.stdout.write(json.dumps({"app":"portwallet","version":v,"page":p,"message":m,"sequence":n,"issued":n,"expires":n+60*86400},separators=(",",":")))' \
            "$3" "$4" "${5:-}" "$now" > notice.json
        openssl pkeyutl -sign -inkey "$2" -rawin -in notice.json | od -An -tx1 -v | tr -d ' \n' > notice.json.sig
        echo "Wrote notice.json and notice.json.sig (sequence $now, expires $(date -d @$((now + 60*86400)) +%F 2>/dev/null || echo "in 60 days"))" ;;
    verify)
        [ $# = 4 ] || die "usage: verify HEX NOTICE SIG"
        d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
        python3 -I -c 'import sys; k,s,o=sys.argv[1:4]
open(o+"/pub.der","wb").write(bytes.fromhex("302a300506032b6570032100"+k))
open(o+"/sig","wb").write(bytes.fromhex(open(s).read().strip()))' "$2" "$4" "$d"
        openssl pkeyutl -verify -pubin -inkey "$d/pub.der" -keyform DER -rawin -in "$3" -sigfile "$d/sig" ;;
    *) sed -n '2,15p' "$0"; exit 1 ;;
esac
