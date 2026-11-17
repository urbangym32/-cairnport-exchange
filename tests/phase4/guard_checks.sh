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
# patch 0014: external rollback witness. Restore BOTH guard copies (and so the wallet's view) to a backup taken
# before a signed payout, and run a second copy from the same backup "on another host" (another directory).
if [[ ${SKIP_WITNESS:-0} != 1 ]]; then
  WD="$W/witness-data"; WPORT=$((20000 + RANDOM % 20000))
  python3 -I tools/witness/witness.py --dir "$WD" --port $WPORT > "$W/witness.log" 2>&1 & WPID=$!
  sleep 1
  WOPT="-Dcairnport.witnessUrl=http://127.0.0.1:$WPORT"
  wrun() { java $WOPT -cp "$JAR:$W/cls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|wrecover|recoveryRequired=)" ; }
  check() { local ok=PASS; [[ $2 == *"$3"* ]] || { ok=FAIL; status=1; }; echo "$ok witness: $1 -> $2"; }
  d="$W/wit"; mkdir -p "$d"; wrun wbase "$d" >/dev/null
  cp -a "$d" "$W/wit-backup"; cp -a "$d" "$W/wit-otherhost"
  check "first payout signed with the witness up" "$(wrun wsign "$d" 'buyer=A:1;seller=B:2')" "-> signed recoveryRequired=false"
  rm -rf "$d"; cp -a "$W/wit-backup" "$d"   # restore wallet dir and every guard copy to the old backup
  check "old backup restored (anchor and mirror agree): load detects it" "$(wrun show "$d")" "recoveryRequired=true"
  check "restored copy signs a conflicting allocation" "$(wrun wsign "$d" 'buyer=A:2;seller=B:1')" "signing_stopped,_recovery_required:_guard_state_does_not_match_the_external_witness"
  check "control without the witness: the same restore is not detected locally" \
        "$(rm -rf "$W/ctl"; cp -a "$W/wit-backup" "$W/ctl"; run GuardChecks show "$W/ctl")" "recoveryRequired=false"
  check "operator recovery merges the witness record" "$(wrun wrecover "$d")" "applied=true payouts=1 merged=true"
  check "after recovery the conflicting allocation is still refused" "$(wrun wsign "$d" 'buyer=A:2;seller=B:1')" "a_different_payout_(NORMAL_SIGNED,_buyer=A:1;seller=B:2)_is_still_live"
  check "copy of the same backup on another host signs a conflicting allocation" "$(wrun wsign "$W/wit-otherhost" 'buyer=A:2;seller=B:1')" "does_not_match_the_external_witness"
  kill $WPID; wait $WPID 2>/dev/null
  d2="$W/wit2"; mkdir -p "$d2"; python3 -I tools/witness/witness.py --dir "$W/wd2" --port $WPORT > /dev/null 2>&1 & WPID=$!; sleep 1
  wrun wbase "$d2" >/dev/null; kill $WPID; wait $WPID 2>/dev/null
  check "witness unreachable: signing refused" "$(wrun wsign "$d2" 'buyer=A:1;seller=B:2')" "external_witness_unreachable"
fi
exit $status
