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
# 0034 (s8b): crash before/after the witness accepts a write and before/after its acknowledgement is saved, then
# restart (a) with the witness up, (b) with the witness down for a while (local saves only), (c) without the
# witness setting. A legitimate restart must resume; a backup taken at the crash must stay blocked once the
# live copy has moved on.
if [[ ${SKIP_WITNESS:-0} != 1 ]]; then
  WPORT=$((20000 + RANDOM % 20000)); WOPT="-Dcairnport.witnessUrl=http://127.0.0.1:$WPORT"
  wup() { python3 -I tools/witness/witness.py --dir "$1" --port $WPORT > /dev/null 2>&1 & WPID=$!; sleep 1; }
  wdown() { kill $WPID; wait $WPID 2>/dev/null; }
  wrun() { java $WOPT -cp "$JAR:$W/cls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|wrecover|recoveryRequired=|touch)" ; }
  nrun() { java -cp "$JAR:$W/cls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wsign|recoveryRequired=|touch)" ; }
  check() { local ok=PASS; [[ $2 == *"$3"* ]] || { ok=FAIL; status=1; }; echo "$ok ack: $1 -> $2"; }
  for stage in witness-before-put witness-accepted ack-saved; do
    for restart in up down-then-up no-setting; do
      d="$W/ack-$stage-$restart"; WD="$W/ackwd-$stage-$restart"; mkdir -p "$d"; wup "$WD"
      wrun wbase "$d" >/dev/null
      h=$(java $WOPT -Dcairnport.test.haltAt=$stage -cp "$JAR:$W/cls" GuardChecks wsign "$d" 'buyer=A:1;seller=B:2' 2>&1 | grep -c "CAIRNPORT-TEST-HALT $stage"; echo "rc=${PIPESTATUS[0]}")
      check "$stage/$restart: crashed at $stage" "$(echo $h | tr '\n' ' ')" "1 rc=77"
      rm -rf "$d.bk"; cp -a "$d" "$d.bk"
      case $restart in
        up) ;;
        down-then-up)
          wdown
          check "$stage/$restart: witness down, restart saves locally" "$(wrun touch "$d"; wrun touch "$d"; wrun show "$d")" "recoveryRequired=false"
          check "$stage/$restart: witness down, signing refused" "$(wrun wsign "$d" 'buyer=A:1;seller=B:2')" "external_witness_unreachable"
          wup "$WD" ;;
        no-setting)
          check "$stage/$restart: restart without the witness setting, signing refused" "$(nrun wsign "$d" 'buyer=A:1;seller=B:2')" "protected_by_the_external_witness"
          ;;
      esac
      check "$stage/$restart: legitimate restart resumes (same allocation)" "$(wrun wsign "$d" 'buyer=A:1;seller=B:2')" "-> signed recoveryRequired=false"
      check "$stage/$restart: backup from the crash, conflicting allocation, blocked" "$(wrun wsign "$d.bk" 'buyer=A:2;seller=B:1')" "does_not_match_the_external_witness"
      check "$stage/$restart: live copy still refuses a conflicting allocation" "$(wrun wsign "$d" 'buyer=A:2;seller=B:1')" "a_different_payout"
      wdown
    done
  done
  # the witness comes back while the node runs (no restart): the first write is refused (stale base), the guard
  # re-reads the witness, recognises its own state and continues
  d="$W/ack-inprocess"; WD="$W/ackwd-inprocess"; mkdir -p "$d"; wup "$WD"
  wrun wbase "$d" >/dev/null
  java $WOPT -Dcairnport.test.haltAt=witness-accepted -cp "$JAR:$W/cls" GuardChecks wsign "$d" 'buyer=A:1;seller=B:2' > /dev/null 2>&1
  cp -a "$d" "$d.bk"
  wdown
  (wrun wsignlater "$d" 'buyer=A:1;seller=B:2' "$W/go" > "$W/inproc.out") & IP=$!
  sleep 8; wup "$WD"; touch "$W/go"; wait $IP
  check "witness back while running: guard recognises its own state and signs" "$(cat "$W/inproc.out")" "-> signed recoveryRequired=false"
  check "witness back while running: backup from the crash still blocked" "$(wrun wsign "$d.bk" 'buyer=A:2;seller=B:1')" "does_not_match_the_external_witness"
  wdown
  # AppSec M1 (first cut of 0034): two copies of one snapshot before any payout. The original saves locally while the
  # witness is down; the copy then writes to the witness. Payouts are equal (none), so a digest over payouts alone
  # matched and the original took the copy's witness state as its own. The per-save id must keep them apart.
  d="$W/ack-fork"; WD="$W/ackwd-fork"; mkdir -p "$d"; wup "$WD"
  wrun wbase "$d" >/dev/null; rm -rf "$d.bk"; cp -a "$d" "$d.bk"
  wdown; wrun touch "$d" >/dev/null; wrun touch "$d" >/dev/null; wup "$WD"
  wrun touch "$d.bk" >/dev/null
  check "fork before any payout: the copy that wrote to the witness continues" "$(wrun show "$d.bk")" "recoveryRequired=false"
  check "fork before any payout: the other copy does not take the copy's witness state as its own" "$(wrun show "$d")" "recoveryRequired=true"
  r1=$(wrun wsign "$d.bk" 'buyer=A:1;seller=B:2'); r2=$(wrun wsign "$d" 'buyer=A:2;seller=B:1')
  check "fork before any payout: only one copy signs" "$r1 | $r2" "-> signed recoveryRequired=false | wsign buyer=A:2;seller=B:1 -> refused("
  wdown
  # review m2: an old backup that saves locally (witness unreachable to it) until its seq passes the witness seq,
  # while the live copy kept writing with no new payouts. It must not take the live copy's witness state.
  d="$W/ack-catchup"; WD="$W/ackwd-catchup"; mkdir -p "$d"; wup "$WD"
  wrun wbase "$d" >/dev/null; rm -rf "$d.bk"; cp -a "$d" "$d.bk"
  for i in 1 2 3; do wrun touch "$d" >/dev/null; done
  wdown; for i in 1 2 3 4 5 6; do wrun touch "$d.bk" >/dev/null; done; wup "$WD"
  check "backup caught up by local saves: blocked" "$(wrun wsign "$d.bk" 'buyer=A:2;seller=B:1')" "does_not_match_the_external_witness"
  check "backup caught up by local saves: live copy continues" "$(wrun wsign "$d" 'buyer=A:1;seller=B:2')" "-> signed recoveryRequired=false"
  wdown
  # review m1: crash around the PAYOUT RECORD (armed just before recordPayout), then restart
  for stage in witness-before-put witness-accepted; do
    d="$W/ack-rec-$stage"; WD="$W/ackwd-rec-$stage"; mkdir -p "$d"; wup "$WD"
    wrun wbase "$d" >/dev/null; rm -rf "$d.pre"; cp -a "$d" "$d.pre"
    h=$(java $WOPT -Dcairnport.test.haltAt=$stage -Dcairnport.test.haltArmFile="$W/arm-$stage" -DarmBeforeRecord="$W/arm-$stage" -cp "$JAR:$W/cls" GuardChecks wsign "$d" 'buyer=A:1;seller=B:2' 2>&1 | grep -c "CAIRNPORT-TEST-HALT $stage"; echo "rc=${PIPESTATUS[0]}")
    check "payout record/$stage: crashed while recording the payout" "$(echo $h | tr '\n' ' ')" "1 rc=77"
    rm -rf "$d.bk"; cp -a "$d" "$d.bk"
    check "payout record/$stage: restart keeps the record, no recovery" "$(wrun show "$d")" "recoveryRequired=false nonceFresh=false payouts=1"
    check "payout record/$stage: restart signs the same allocation again" "$(wrun wsign "$d" 'buyer=A:1;seller=B:2')" "-> signed recoveryRequired=false"
    check "payout record/$stage: restart refuses a conflicting allocation" "$(wrun wsign "$d" 'buyer=A:2;seller=B:1')" "a_different_payout"
    check "payout record/$stage: copy from before the record, conflicting allocation, blocked" "$(wrun wsign "$d.pre" 'buyer=A:2;seller=B:1')" "does_not_match_the_external_witness"
    check "payout record/$stage: copy from the crash, conflicting allocation, blocked" "$(wrun wsign "$d.bk" 'buyer=A:2;seller=B:1')" "refused("
    wdown
  done
  # review N1: upgrade of an in-flight witnessed trade written by 0033 (OLDJAR): 0033 saves the acknowledgement one
  # save late, so after a normal stop the witness holds seq while the file says seq-1. 0034 must still match it.
  if [[ -n ${OLDJAR:-} ]]; then
    javac -cp "$OLDJAR" -d "$W/oldcls" tests/phase4/GuardChecks.java 2>&1 | grep -v JAVA_TOOL_OPTIONS
    orun() { java $WOPT -cp "$OLDJAR:$W/oldcls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|recoveryRequired=|touch)" ; }
    d="$W/ack-upgrade"; WD="$W/ackwd-upgrade"; mkdir -p "$d"; wup "$WD"
    orun wbase "$d" >/dev/null; rm -rf "$d.bk"; cp -a "$d" "$d.bk"
    check "upgrade: 0033 file has the lagging acknowledgement" "$(python3 -c "import json;s=json.load(open('$d/.cairnport-anchor/node/t1.json'));w=json.load(open('$WD/node/t1.json'));print('saveId' in s, s['seq']-s['witnessAcked'], w['seq']==s['seq'])")" "False 1 True"
    check "upgrade: 0034 loads the 0033 trade without recovery and signs" "$(wrun wsign "$d" 'buyer=A:1;seller=B:2')" "-> signed recoveryRequired=false"
    check "upgrade: 0033-era backup, conflicting allocation, blocked" "$(wrun wsign "$d.bk" 'buyer=A:2;seller=B:1')" "does_not_match_the_external_witness"
    wdown
  fi
fi
exit $status
