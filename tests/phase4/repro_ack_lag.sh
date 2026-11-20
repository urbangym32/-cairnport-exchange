#!/usr/bin/env bash
# s8b cause, class level: a witnessed trade, a normal stop, ONE restart while the witness is unreachable (local
# saves only), then the witness is back. Expected: signing resumes. 0033: RECOVERY REQUIRED (the acknowledgement
# of the last accepted write was saved one save late, so the copy no longer recognises the witness state).
# Variant 2: the same with a restart WITHOUT -Dcairnport.witnessUrl (what the old s8b harness did).
set -uo pipefail
cd "$(dirname "$0")/../.."
JAR=${JAR:-build/haveno/daemon.jar}
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
javac -cp "$JAR" -d "$W/cls" tests/phase4/GuardChecks.java 2>&1 | grep -v JAVA_TOOL_OPTIONS
P=$((20000 + RANDOM % 20000)); WOPT="-Dcairnport.witnessUrl=http://127.0.0.1:$P"
r() { java $WOPT -cp "$JAR:$W/cls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|recoveryRequired=|touch)"; }
n() { java -cp "$JAR:$W/cls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|recoveryRequired=|touch)"; }
up() { python3 -I tools/witness/witness.py --dir "$1" --port $P > /dev/null 2>&1 & WP=$!; sleep 1; }
st() { python3 -c "import json;s=json.load(open('$1/.cairnport-anchor/node/t1.json'));print('local seq',s['seq'],'saved ack',s['witnessAcked'],'| witness seq',json.load(open('$2/node/t1.json'))['seq'])"; }
echo "jar sha256 $(sha256sum "$JAR" | cut -c1-16)"
for v in witness-unreachable no-witness-setting; do
  d="$W/$v"; wd="$W/wd-$v"; mkdir -p "$d"; up "$wd"
  r wbase "$d" >/dev/null
  if [[ $v == witness-unreachable ]]; then kill $WP; wait $WP 2>/dev/null; r touch "$d" >/dev/null; up "$wd"
  else n touch "$d" >/dev/null; fi
  echo "$v: before signing: $(st "$d" "$wd")"
  echo "$v: $(r wsign "$d" 'buyer=A:1;seller=B:2')"
  kill $WP; wait $WP 2>/dev/null
done
