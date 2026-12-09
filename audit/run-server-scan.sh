#!/usr/bin/env bash
# Outside-in scan of a Cairnport server (Electrum, seed node, market-data API host).
# ONLY run this against servers you own or have written permission to test.
#
#   audit/run-server-scan.sh HOST [API_URL] [OUTDIR]
#     HOST     public hostname or IP of the server
#     API_URL  market-data API base URL if it is published, e.g. https://api.example.org
#
# Pass criteria (audit plan, area 8):
#   - nmap: only the ports you intend to publish are open (list them in EXPECTED_PORTS)
#   - nuclei: 0 critical/high findings
#   - testssl: no "NOT ok" / "VULNERABLE" lines on TLS ports
#   - slowhttptest: the API is still answering at the end ("service available: YES")
set -uo pipefail
HOST=${1:?usage: run-server-scan.sh HOST [API_URL] [OUTDIR]}; API=${2:-}
OUT=${3:-server-scan-$HOST-$(date -u +%Y%m%d-%H%M%S)}; mkdir -p "$OUT"
EXPECTED_PORTS=${EXPECTED_PORTS:-"50002"}   # e.g. "50002 443"; Tor-only services expose none
fails=0

nmap -Pn -sT -p- --open -oG "$OUT/nmap.gnmap" "$HOST" > "$OUT/nmap.txt"
open=$(grep -oE '[0-9]+/open' "$OUT/nmap.gnmap" | cut -d/ -f1 | sort -n | tr '\n' ' ')
extra=$(for p in $open; do [[ " $EXPECTED_PORTS " == *" $p "* ]] || echo -n "$p "; done)
if [[ -z $extra ]]; then echo "PASS nmap: open ports [$open] all expected"; else echo "FAIL nmap: unexpected open ports [$extra]"; fails=$((fails+1)); fi

nuclei -silent -u "$HOST" ${API:+-u "$API"} -severity critical,high -o "$OUT/nuclei.txt" > /dev/null 2>&1
n=$(grep -c . "$OUT/nuclei.txt" 2>/dev/null || echo 0)
if [[ $n == 0 ]]; then echo "PASS nuclei: 0 critical/high"; else echo "FAIL nuclei: $n critical/high, see nuclei.txt"; fails=$((fails+1)); fi

for p in $open; do
  testssl --quiet --color 0 "$HOST:$p" > "$OUT/testssl-$p.txt" 2>&1 || true
  if grep -qE 'NOT ok|VULNERABLE' "$OUT/testssl-$p.txt"; then echo "FAIL testssl $p: see testssl-$p.txt"; fails=$((fails+1))
  elif grep -q 'Testing protocols' "$OUT/testssl-$p.txt"; then echo "PASS testssl $p"; fi
done

if [[ -n $API ]]; then
  slowhttptest -c 1000 -H -i 10 -r 200 -t GET -u "$API" -x 24 -p 3 -l 120 -g -o "$OUT/slowhttp" > "$OUT/slowhttp.txt" 2>&1
  if grep -q 'service available:.*YES' "$OUT/slowhttp.txt"; then echo "PASS slowhttptest: API stayed up under 1000 slow connections"
  else echo "FAIL slowhttptest: API stopped answering, see slowhttp.txt"; fails=$((fails+1)); fi
fi
echo "Results: $OUT"; exit $(( fails > 0 ))
