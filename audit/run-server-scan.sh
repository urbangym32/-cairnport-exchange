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
for t in nmap nuclei testssl; do
  command -v "$t" >/dev/null || { echo "FAIL: $t is not installed (run audit/setup-wsl.sh)"; exit 1; }
done
[[ -z $API ]] || command -v slowhttptest >/dev/null || { echo "FAIL: slowhttptest is not installed"; exit 1; }

if ! nmap -Pn -sT -p- --open -oG "$OUT/nmap.gnmap" "$HOST" > "$OUT/nmap.txt" 2>&1 || ! grep -q '^# Nmap done' "$OUT/nmap.gnmap"; then
  echo "FAIL nmap: scan did not complete, see nmap.txt"; exit 1
fi
open=$(grep -oE '[0-9]+/open' "$OUT/nmap.gnmap" | cut -d/ -f1 | sort -n | tr '\n' ' ')
extra=$(for p in $open; do [[ " $EXPECTED_PORTS " == *" $p "* ]] || echo -n "$p "; done)
if [[ -z $extra ]]; then echo "PASS nmap: open ports [$open] all expected"; else echo "FAIL nmap: unexpected open ports [$extra]"; fails=$((fails+1)); fi

: > "$OUT/nuclei.txt"
if ! nuclei -silent -u "$HOST" ${API:+-u "$API"} -severity critical,high -o "$OUT/nuclei.txt" > "$OUT/nuclei.log" 2>&1; then
  echo "FAIL nuclei: scan did not complete, see nuclei.log"; fails=$((fails+1)); n=error
else
  n=$(grep -c . "$OUT/nuclei.txt"; true)
fi
if [[ $n == error ]]; then :
elif [[ $n == 0 ]]; then echo "PASS nuclei: 0 critical/high"; else echo "FAIL nuclei: $n critical/high, see nuclei.txt"; fails=$((fails+1)); fi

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
