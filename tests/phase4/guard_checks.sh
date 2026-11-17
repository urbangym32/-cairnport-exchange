#!/usr/bin/env bash
# Haveno guard checks (review fixes 2, 3, 4 and submit classification). Fix 4: halt the guard at every save
# stage, then load it in a new JVM.
# Expected: never an empty history or a fresh flag; at worst a detected restore (anchor ahead of mirror),
# which makes the wallet stale (fresh export needed), or recovery required.
set -uo pipefail
cd "$(dirname "$0")/../.."
JAR=${JAR:-build/haveno/daemon.jar}
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
javac -cp "$JAR" -d "$W/cls" tests/phase4/GuardChecks.java 2>&1 | grep -v JAVA_TOOL_OPTIONS
run() { java -cp "$JAR:$W/cls" "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -vE "JAVA_TOOL_OPTIONS|SLF4J|^\s*$" | grep -E "CAIRNPORT-TEST-HALT|done|recoveryRequired=" ; }
status=0
for stage in anchor-tmp-partial anchor-tmp-written anchor-replaced mirror-tmp-partial mirror-tmp-written mirror-replaced; do
  d="$W/$stage"; mkdir -p "$d"
  run GuardChecks init "$d" >/dev/null
  halt=$(java -Dcairnport.test.haltAt=$stage -cp "$JAR:$W/cls" GuardChecks touch "$d" 2>&1 | grep -c "CAIRNPORT-TEST-HALT $stage"; echo "rc=${PIPESTATUS[0]}")
  shown=$(run GuardChecks show "$d")
  ok=PASS
  [[ $halt == *"rc=77"* ]] || ok=FAIL
  [[ $shown == *"nonceFresh=false"* && $shown == *"payouts=1"* ]] || ok=FAIL
  [[ $ok == FAIL ]] && status=1
  echo "$ok halt at $stage -> $(echo $halt | tr '\n' ' ') | after restart: $shown"
done
# review fix 3: corrupted / missing guard files for a trade that has a wallet
for case in corrupt-anchor delete-anchor delete-both corrupt-both; do
  d="$W/$case"; mkdir -p "$d"
  run GuardChecks init "$d" >/dev/null
  A="$d/.cairnport-anchor/node/t1.json"; M="$d/node/cairnport/trade-safety/t1.json"
  case $case in
    corrupt-anchor) head -c 40 "$A" > "$A.x" && mv "$A.x" "$A" ;;
    delete-anchor) rm "$A" ;;
    delete-both) rm "$A" "$M" ;;
    corrupt-both) printf 'garbage' > "$A"; printf '[]' > "$M" ;;
  esac
  shown=$(run GuardChecks show "$d")
  ok=PASS; [[ $shown == *"recoveryRequired=true"* && $shown == *"nonceFresh=false"* ]] || { ok=FAIL; status=1; }
  echo "$ok guard $case (trade has a wallet) -> $shown"
done
# review fix 2: reopen between the checks and the signature
d="$W/reopen"; mkdir -p "$d"; run GuardChecks init "$d" >/dev/null
out=$(java -cp "$JAR:$W/cls" GuardChecks reopen "$d" 2>&1 | grep freshBeforeReopen)
ok=PASS; [[ $out == *"freshBeforeReopen=allowed"* && $out == *"afterReopen=refused"* ]] || { ok=FAIL; status=1; }
echo "$ok wallet reopened after a fresh export, before signing -> $out"
# submit-failure classification: only a permanent rejection may end a payout
d="$W/classify"; mkdir -p "$d"; run GuardChecks init "$d" >/dev/null
while read -r line; do echo "$line"; [[ $line == FAIL* ]] && status=1; done < <(java -cp "$JAR:$W/cls" GuardChecks classify "$d" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(PASS|FAIL) classify")
# operator recovery: applied only when the escrow is proven unspent (chain state read and not spent or spending)
d="$W/recover"; mkdir -p "$d"; run GuardChecks init "$d" >/dev/null
while read -r line; do echo "$line"; [[ $line == FAIL* ]] && status=1; done < <(java -cp "$JAR:$W/cls" GuardChecks recover "$d" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(PASS|FAIL) recover")
# patch 0011: reorg suspension from a deposit that the daemon reports elsewhere; survives a reload
d="$W/reorg"; mkdir -p "$d"; run GuardChecks init "$d" >/dev/null
while read -r line; do echo "$line"; [[ $line == FAIL* ]] && status=1; done < <(java -cp "$JAR:$W/cls" GuardChecks reorg "$d" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(PASS|FAIL) reorg")
exit $status
