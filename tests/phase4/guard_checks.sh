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
# 0035: a node needs a witness (node policy); the checks that predate the witness run with the testnet-only hook
NOW="-Dcairnport.test.allowNoWitness=true"
# 0035: the witness requires a key per node (HMAC); the test node is called "node"
mkdir -p "$W/tok"; head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$W/tok/node.token"
mktokens() { python3 -c "import hashlib,json,sys;print(json.dumps({'node':hashlib.sha256(open(sys.argv[1]).read().strip().encode()).hexdigest()}))" "$1"; }
mktokens "$W/tok/node.token" > "$W/node-tokens.json"
KOPT="-Dcairnport.witnessTokenFile=$W/tok/%n.token"
# 1.0.4: OPEN_ENROL=1 runs the witness checks with open enrolment (each node makes its own key and joins by itself,
# as on VEY mainnet) instead of a key file per node
WAUTH() { echo --node-tokens "${1:-$W/node-tokens.json}"; }
if [[ ${OPEN_ENROL:-0} == 1 ]]; then
  KOPT="-Dcairnport.witnessOpenEnrolment=true"
  WAUTH() { echo --open-enrolment "$W/enrolled-$WPORT.jsonl"; }
fi
run() { java $NOW -cp "$JAR:$W/cls" "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -vE "JAVA_TOOL_OPTIONS|SLF4J|^\s*$" | grep -E "CAIRNPORT-TEST-HALT|done|recoveryRequired=" ; }
status=0
for stage in anchor-tmp-partial anchor-tmp-written anchor-replaced mirror-tmp-partial mirror-tmp-written mirror-replaced; do
  d="$W/$stage"; mkdir -p "$d"
  run GuardChecks init "$d" >/dev/null
  halt=$(java $NOW -Dcairnport.test.haltAt=$stage -cp "$JAR:$W/cls" GuardChecks touch "$d" 2>&1 | grep -c "CAIRNPORT-TEST-HALT $stage"; echo "rc=${PIPESTATUS[0]}")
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
out=$(java $NOW -cp "$JAR:$W/cls" GuardChecks reopen "$d" 2>&1 | grep freshBeforeReopen)
ok=PASS; [[ $out == *"freshBeforeReopen=allowed"* && $out == *"afterReopen=refused"* ]] || { ok=FAIL; status=1; }
echo "$ok wallet reopened after a fresh export, before signing -> $out"
# submit-failure classification: only a permanent rejection may end a payout
d="$W/classify"; mkdir -p "$d"; run GuardChecks init "$d" >/dev/null
while read -r line; do echo "$line"; [[ $line == FAIL* ]] && status=1; done < <(java $NOW -cp "$JAR:$W/cls" GuardChecks classify "$d" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(PASS|FAIL) classify")
# operator recovery: applied only when the escrow is proven unspent (chain state read and not spent or spending)
d="$W/recover"; mkdir -p "$d"; run GuardChecks init "$d" >/dev/null
while read -r line; do echo "$line"; [[ $line == FAIL* ]] && status=1; done < <(java $NOW -cp "$JAR:$W/cls" GuardChecks recover "$d" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(PASS|FAIL) recover")
# patch 0011: reorg suspension from a deposit that the daemon reports elsewhere; survives a reload
d="$W/reorg"; mkdir -p "$d"; run GuardChecks init "$d" >/dev/null
while read -r line; do echo "$line"; [[ $line == FAIL* ]] && status=1; done < <(java $NOW -cp "$JAR:$W/cls" GuardChecks reorg "$d" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(PASS|FAIL) reorg")
# patch 0014: external rollback witness. Restore BOTH guard copies (and so the wallet's view) to a backup taken
# before a signed payout, and run a second copy from the same backup "on another host" (another directory).
if [[ ${SKIP_WITNESS:-0} != 1 ]]; then
  WD="$W/witness-data"; WPORT=$((20000 + RANDOM % 20000))
  python3 -I tools/witness/witness.py --dir "$WD" --port $WPORT $(WAUTH) > "$W/witness.log" 2>&1 & WPID=$!
  sleep 1
  WOPT="-Dcairnport.witnessUrl=http://127.0.0.1:$WPORT $KOPT"
  wrun() { java $WOPT -cp "$JAR:$W/cls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|wdcheck|wrecover|recoveryRequired=)" ; }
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
  d2="$W/wit2"; mkdir -p "$d2"; python3 -I tools/witness/witness.py --dir "$W/wd2" --port $WPORT $(WAUTH) > /dev/null 2>&1 & WPID=$!; sleep 1
  wrun wbase "$d2" >/dev/null; kill $WPID; wait $WPID 2>/dev/null
  check "witness unreachable: signing refused" "$(wrun wsign "$d2" 'buyer=A:1;seller=B:2')" "external_witness_unreachable"
fi
# 0034 (s8b): crash before/after the witness accepts a write and before/after its acknowledgement is saved, then
# restart (a) with the witness up, (b) with the witness down for a while (local saves only), (c) without the
# witness setting. A legitimate restart must resume; a backup taken at the crash must stay blocked once the
# live copy has moved on.
if [[ ${SKIP_WITNESS:-0} != 1 ]]; then
  WPORT=$((20000 + RANDOM % 20000)); WOPT="-Dcairnport.witnessUrl=http://127.0.0.1:$WPORT $KOPT"
  wup() { python3 -I tools/witness/witness.py --dir "$1" --port $WPORT $(WAUTH "${2:-}") > /dev/null 2>&1 & WPID=$!; sleep 1; }
  wdown() { kill $WPID; wait $WPID 2>/dev/null; }
  wrun() { java $WOPT -cp "$JAR:$W/cls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|wdcheck|wrecover|recoveryRequired=|touch)" ; }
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
  for stage in witness-before-put witness-accepted ack-saved; do
    d="$W/ack-rec-$stage"; WD="$W/ackwd-rec-$stage"; mkdir -p "$d"; wup "$WD"
    wrun wbase "$d" >/dev/null; rm -rf "$d.pre"; cp -a "$d" "$d.pre"
    arm="-DarmBeforeRecord=$W/arm-$stage"; [[ $stage == ack-saved ]] && arm="-DarmAfterRecord=$W/arm-$stage"  # 0035 (T3): the record's own acknowledgement
    h=$(java $WOPT -Dcairnport.test.haltAt=$stage -Dcairnport.test.haltArmFile="$W/arm-$stage" $arm -cp "$JAR:$W/cls" GuardChecks wsign "$d" 'buyer=A:1;seller=B:2' 2>&1 | grep -c "CAIRNPORT-TEST-HALT $stage"; echo "rc=${PIPESTATUS[0]}")
    check "payout record/$stage: crashed while recording the payout" "$(echo $h | tr '\n' ' ')" "1 rc=77"
    rm -rf "$d.bk"; cp -a "$d" "$d.bk"
    check "payout record/$stage: restart keeps the record, no recovery" "$(wrun show "$d")" "recoveryRequired=false nonceFresh=false payouts=1"
    check "payout record/$stage: restart signs the same allocation again" "$(wrun wsign "$d" 'buyer=A:1;seller=B:2')" "-> signed recoveryRequired=false"
    check "payout record/$stage: restart refuses a conflicting allocation" "$(wrun wsign "$d" 'buyer=A:2;seller=B:1')" "a_different_payout"
    check "payout record/$stage: copy from before the record, conflicting allocation, blocked" "$(wrun wsign "$d.pre" 'buyer=A:2;seller=B:1')" "does_not_match_the_external_witness"
    # 0035 (AppSec L5): blocked by the witness, not merely by the local one-allocation rule
    check "payout record/$stage: copy from the crash, conflicting allocation, blocked by the witness" "$(wrun wsign "$d.bk" 'buyer=A:2;seller=B:1')" "recovery_required:_guard_state_does_not_match_the_external_witness"
    wdown
  done
  # ------------------------------------------------ 0035 ------------------------------------------------
  c5() { local ok=PASS; [[ $2 == *"$3"* ]] || { ok=FAIL; status=1; }; echo "$ok 0035: $1 -> $2"; }
  jrun() { java "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|wrecover|recoveryRequired=|touch|policy)" ; }
  A12='buyer=A:1;seller=B:2'; A21='buyer=A:2;seller=B:1'
  # T4 (review m4): the offer cap is reached while the witness is down; the guard must write and sign again once it is
  # back (0034 could not: nothing was pruned at the cap), and a copy taken at the cap stays blocked
  CAP="-Dcairnport.test.maxWitnessOffers=3"
  d="$W/cap"; WD="$W/capwd"; mkdir -p "$d"; wup "$WD"
  jrun $WOPT $CAP -cp "$JAR:$W/cls" GuardChecks wbase "$d" >/dev/null
  wdown; for i in 1 2 3; do jrun $WOPT $CAP -cp "$JAR:$W/cls" GuardChecks touch "$d" >/dev/null; done
  rm -rf "$d.bk"; cp -a "$d" "$d.bk"
  c5 "offer cap: at most 3 unacknowledged states recorded; the skip logged once per run (2 runs at the cap)" \
     "$(python3 -c "import json;s=json.load(open('$d/.cairnport-anchor/node/t1.json'));print(len(s['witnessOffered']), sum('write skipped' in e for e in s['events']))")" "3 2"
  wup "$WD"
  c5 "offer cap: witness back, the guard writes again and signs" "$(jrun $WOPT $CAP -cp "$JAR:$W/cls" GuardChecks wsign "$d" "$A12")" "-> signed recoveryRequired=false"
  c5 "offer cap: copy taken at the cap, conflicting allocation, blocked by the witness" "$(jrun $WOPT $CAP -cp "$JAR:$W/cls" GuardChecks wsign "$d.bk" "$A21")" "recovery_required:_guard_state_does_not_match_the_external_witness"
  wdown
  # T5 (review m6): crash right after the witness accepted the re-sent write on the 409 path
  d="$W/r409"; WD="$W/r409wd"; mkdir -p "$d"; wup "$WD"
  wrun wbase "$d" >/dev/null
  java $WOPT -Dcairnport.test.haltAt=witness-accepted -cp "$JAR:$W/cls" GuardChecks wsign "$d" "$A12" > /dev/null 2>&1
  rm -rf "$d.pre"; cp -a "$d" "$d.pre"; wdown; rm -f "$W/go409"
  (java $WOPT -Dcairnport.test.haltAt=witness-accepted-retry -cp "$JAR:$W/cls" GuardChecks wsignlater "$d" "$A12" "$W/go409" > "$W/r409.out" 2>&1; echo "rc=$?" >> "$W/r409.out") & IP=$!
  sleep 8; wup "$WD"; touch "$W/go409"; wait $IP
  c5 "409 path: refused write, re-read, re-sent, crashed after the witness accepted it" "$(grep -c 'CAIRNPORT-TEST-HALT witness-accepted-retry' "$W/r409.out") $(grep rc= "$W/r409.out")" "1 rc=77"
  c5 "409 path: restart resumes and signs the same allocation" "$(wrun wsign "$d" "$A12")" "-> signed recoveryRequired=false"
  c5 "409 path: copy from before the crash, conflicting allocation, blocked by the witness" "$(wrun wsign "$d.pre" "$A21")" "recovery_required:_guard_state_does_not_match_the_external_witness"
  # T8 / B3 (AppSec L1): a consistent edit of anchor and mirror that drops the payout record no longer matches the
  # witness (it holds the record); recovery merges it back and the conflicting allocation stays refused
  python3 - "$d" <<'PY'
import json, sys
d = sys.argv[1]
a, m = d + "/.cairnport-anchor/node/t1.json", d + "/node/cairnport/trade-safety/t1.json"
s = json.load(open(a)); s["payouts"] = []
t = json.dumps(s, indent=2)
open(a, "w").write(t); open(m, "w").write(t)
PY
  c5 "edited guard files without the payout record: conflicting allocation blocked by the witness" "$(wrun wsign "$d" "$A21")" "recovery_required:_guard_state_does_not_match_the_external_witness"
  c5 "edited guard files: operator recovery merges the witness's record back" "$(wrun wrecover "$d")" "applied=true payouts=1 merged=true"
  c5 "edited guard files: after recovery the conflicting allocation is still refused" "$(wrun wsign "$d" "$A21")" "a_different_payout"
  # 0036 (Code Reviewer R1, AppSec P1): a consistent edit that keeps the record but changes its status. The witness
  # accepts the status (it cannot see the chain), so the node checks the reason itself before treating it as resolved
  for st in SETTLED_ON_CHAIN SUPERSEDED_BY_RULING REJECTED_PERMANENTLY; do
    python3 - "$d" "$st" <<'PY'
import json, sys
d, st = sys.argv[1], sys.argv[2]
a, m = d + "/.cairnport-anchor/node/t1.json", d + "/node/cairnport/trade-safety/t1.json"
s = json.load(open(a))
for r in s["payouts"]: r["status"] = st
t = json.dumps(s, indent=2)
open(a, "w").write(t); open(m, "w").write(t)
PY
    c5 "edited guard files, record kept but marked $st without evidence: conflicting allocation refused" "$(wrun wsign "$d" "$A21")" "a_different_payout"
    if [ "$st" = REJECTED_PERMANENTLY ]; then
      # Documents backlog K2 (final reviews CR-F1, AS-F1), not a protection: REJECTED cannot be checked locally, so a
      # consistent edit to REJECTED frees the escrow for an arbitrator ruling, even one with an old ruling date
      c5 "K2 documented: edited to REJECTED, a ruling payout with another allocation is not refused (status trusted)" "$(wrun wdcheck "$d" "$A21")" "-> allowed"
    fi
  done
  c5 "baseline: with the record LIVE (restored below), the same ruling payout is refused" "$(python3 - "$d" <<'PY'
import json, sys
d = sys.argv[1]
a, m = d + "/.cairnport-anchor/node/t1.json", d + "/node/cairnport/trade-safety/t1.json"
s = json.load(open(a))
for r in s["payouts"]: r["status"] = "LIVE"
t = json.dumps(s, indent=2)
open(a, "w").write(t); open(m, "w").write(t)
PY
wrun wdcheck "$d" "$A21")" "a_different_payout"
  python3 - "$d" <<'PY'
import json, sys
d = sys.argv[1]
a, m = d + "/.cairnport-anchor/node/t1.json", d + "/node/cairnport/trade-safety/t1.json"
s = json.load(open(a))
for r in s["payouts"]: r["status"] = "LIVE"
t = json.dumps(s, indent=2)
open(a, "w").write(t); open(m, "w").write(t)
PY
  # B4 (AppSec F5): owner-only guard files, no temporary file left
  c5 "guard files are owner-only (0600), no .tmp left" "$(stat -c %a "$d/.cairnport-anchor/node/t1.json" "$d/node/cairnport/trade-safety/t1.json" | tr '\n' ' ')$(find "$d/.cairnport-anchor/node" "$d/node/cairnport/trade-safety" -name '*.tmp' | wc -l)" "600 600 0"
  # B2 (AppSec M3): identity. A witness without this node's key (a fake one), the same witness under another URL, and
  # the right witness with another key for this node are all refused; the real one is accepted again afterwards
  wdown
  mkdir -p "$W/tok2"; head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$W/tok2/node.token"; mktokens "$W/tok2/node.token" > "$W/node-tokens2.json"
  if [[ ${OPEN_ENROL:-0} != 1 ]]; then # open enrolment: the witness is authenticated by its onion address instead
  wup "$WD" "$W/node-tokens2.json"
  c5 "a witness holding another key (fake witness, same data): refused, not authenticated" "$(wrun wsign "$d" "$A12")" "not_authenticated"
  wdown; fi; wup "$WD"
  c5 "same witness reached under another URL: refused (trade bound to its witness)" \
     "$(jrun -Dcairnport.witnessUrl=http://localhost:$WPORT $KOPT -cp "$JAR:$W/cls" GuardChecks wsign "$d" "$A12")" "not_the_one_this_trade_is_bound_to"
  wdown; wup "$WD" "$W/node-tokens2.json"
  c5 "this node's key replaced (witness knows the new key): refused (trade bound to its key)" \
     "$(jrun -Dcairnport.witnessUrl=http://127.0.0.1:$WPORT -Dcairnport.witnessTokenFile=$W/tok2/%n.token -cp "$JAR:$W/cls" GuardChecks wsign "$d" "$A12")" "not_the_one_this_trade_is_bound_to"
  wdown; wup "$WD"
  c5 "real witness and key: signs the agreed allocation again" "$(wrun wsign "$d" "$A12")" "-> signed recoveryRequired=false"
  # B3 (CR i1): the witness lost this trade's record (404) after it protected the trade: a mismatch, not a fresh start
  wdown; rm -f "$WD"/*/t1.json; wup "$WD"
  c5 "witness lost the trade's record: signing stopped, recovery required" "$(wrun wsign "$d" "$A12")" "recovery_required:_guard_state_does_not_match_the_external_witness"
  # 0036 (Code Reviewer R3): the branch itself: acknowledged seq 0 after the witness was used (state of a recovery that
  # adopted a lost record), witness answers 404. 0034c matched this (acked 0 == witness 0) and signed
  python3 - "$d" <<'PY'
import json, sys
d = sys.argv[1]
a, m = d + "/.cairnport-anchor/node/t1.json", d + "/node/cairnport/trade-safety/t1.json"
s = json.load(open(a))
s["witnessAcked"] = 0; s["witnessAckedDigest"] = None; s["witnessUsed"] = True; s["recoveryRequired"] = False; s["recoveryReason"] = None
t = json.dumps(s, indent=2)
open(a, "w").write(t); open(m, "w").write(t)
PY
  wdown; rm -f "$WD"/*/t1.json; wup "$WD"
  c5 "acknowledged 0 after use, witness lost the record (404): signing stopped, not a fresh start" "$(wrun wsign "$d" "$A21")" "recovery_required:_guard_state_does_not_match_the_external_witness"
  wdown
  # B1 / T7 (AppSec M2): node policy. A trade from before any witness use, restarted without the witness setting, is
  # refused; so is an offer or take; a witness without this node's key is refused; the testnet hook that lifts the
  # policy for the old checks never lifts it for a trade the witness has protected
  d="$W/pol"; mkdir -p "$d"; run GuardChecks init "$d" >/dev/null
  c5 "policy: node without a witness, offer or take refused" "$(jrun -cp "$JAR:$W/cls" GuardChecks policy "$d")" "no_external_witness_configured"
  c5 "policy: trade from before the witness, restarted without the setting, signing refused" "$(jrun -cp "$JAR:$W/cls" GuardChecks wsign "$d" "$A12")" "no_external_witness_configured"
  c5 "policy: witness configured without this node's key, refused" "$(jrun -Dcairnport.witnessUrl=http://127.0.0.1:$WPORT -cp "$JAR:$W/cls" GuardChecks policy "$d")" "without_this_node's_key"
  c5 "policy: witness and key configured, allowed" "$(jrun $WOPT -cp "$JAR:$W/cls" GuardChecks policy "$d")" "allowed"
  c5 "policy: the testnet hook does not lift it for a witnessed trade" "$(jrun $NOW -cp "$JAR:$W/cls" GuardChecks wsign "$W/cap" "$A12")" "protected_by_the_external_witness"
  # review N1: upgrade of an in-flight witnessed trade written by 0033 (OLDJAR): 0033 saves the acknowledgement one
  # save late, so after a normal stop the witness holds seq while the file says seq-1. 0034 must still match it.
  if [[ -n ${OLDJAR:-} ]]; then
    javac -cp "$OLDJAR" -d "$W/oldcls" tests/phase4/GuardChecks.java 2>&1 | grep -v JAVA_TOOL_OPTIONS
    orun() { java $WOPT -cp "$OLDJAR:$W/oldcls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|recoveryRequired=|touch)" ; }
    # 0035: the old build speaks the bearer protocol, so its steps run against the witness of its era (OLDWITNESS) on the
    # same data directory; the new build then reads that data with the new witness (records are compatible)
    oup() { python3 -I "$OLDWITNESS" --dir "$1" --port $WPORT --node-tokens "$W/node-tokens.json" > /dev/null 2>&1 & WPID=$!; sleep 1; }
    d="$W/ack-upgrade"; WD="$W/ackwd-upgrade"; mkdir -p "$d"; oup "$WD"
    orun wbase "$d" >/dev/null; rm -rf "$d.bk"; cp -a "$d" "$d.bk"; wdown; wup "$WD"
    check "upgrade: old file has the lagging acknowledgement" "$(python3 -c "import json;s=json.load(open('$d/.cairnport-anchor/node/t1.json'));w=json.load(open('$WD/node/t1.json'));print(s['seq']-s['witnessAcked'], w['seq']==s['seq'])")" "1 True"
    check "upgrade: the new build loads the old trade without recovery and signs" "$(wrun wsign "$d" 'buyer=A:1;seller=B:2')" "-> signed recoveryRequired=false"
    check "upgrade: old-era backup, conflicting allocation, blocked" "$(wrun wsign "$d.bk" 'buyer=A:2;seller=B:1')" "does_not_match_the_external_witness"
    wdown
  fi
fi
# 1.0.4 (review H5, M2): open enrolment. A node whose witness key file is lost does not silently make a new one while
# a trade is bound to the old one; a witness that lost its enrolment list is joined again by itself.
if [[ ${SKIP_WITNESS:-0} != 1 && ${OPEN_ENROL:-0} == 1 ]]; then
  WPORT=$((20000 + RANDOM % 20000)); WOPT="-Dcairnport.witnessUrl=http://127.0.0.1:$WPORT $KOPT"
  oe() { python3 -I tools/witness/witness.py --dir "$1" --port $WPORT --open-enrolment "$2" > /dev/null 2>&1 & WPID=$!; sleep 1; }
  wrun() { java $WOPT -cp "$JAR:$W/cls" GuardChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E "^(wbase|wsign|recoveryRequired=|touch)" ; }
  check() { local ok=PASS; [[ $2 == *"$3"* ]] || { ok=FAIL; status=1; }; echo "$ok open: $1 -> $2"; }
  d="$W/oe"; mkdir -p "$d"; oe "$W/oewd" "$W/oe-enrolled.jsonl"
  wrun wbase "$d" >/dev/null
  cp -a "$d" "$d.keyless"; rm -f "$d.keyless/node/cairnport/witness-key"
  check "lost witness key with a bound trade: no new key, asked to restore it" "$(wrun wsign "$d.keyless" 'buyer=A:1;seller=B:2')" "this_node's_witness_key"
  check "no new key file was made" "$(ls "$d.keyless/node/cairnport/" | grep -c '^witness-key$')" "0"
  wdown; rm -f "$W/oe-enrolled.jsonl"; oe "$W/oewd" "$W/oe-enrolled.jsonl"
  check "witness lost its enrolment list: node joins again by itself and signs" "$(wrun wsign "$d" 'buyer=A:1;seller=B:2')" "-> signed recoveryRequired=false"
  check "after joining again a conflicting allocation is still refused" "$(wrun wsign "$d" 'buyer=A:2;seller=B:1')" "a_different_payout"
  wdown
fi
exit $status
