#!/usr/bin/env python3
"""s21: Phase 4 closure regression tests for the one-sided deposit recovery (Haveno 0035). Isolated testnet only.
The buyer's deposit is dropped (relayOnlyDeposit=taker); bob (maker, buyer) recovers his deposit inputs.

  invalid AMOUNT     the daemon accepts the recovery spend but the response is lost; the spend is then flushed from both
                     pools (the daemon "forgot" it). Each re-broadcast of the identical spend is answered "invalid" (test
                     hook). Haveno is restarted after the first rejection. Expect: the count survives the restart (0035,
                     persisted), a replacement is built only after the 2nd rejection, the old spend stays a candidate, the
                     replacement is mined, RELEASED.
  maxspends AMOUNT   as invalid, with every re-broadcast "invalid" and every relay response lost (each spend flushed).
                     Expect: at most 3 spends per input, then OPERATOR_REVIEW (0035: a real stop, no re-broadcast loop),
                     inputs reserved; after the operator's resume file and a restart without the hooks, the last spend is
                     broadcast again and RELEASED.
  mismatch AMOUNT    the relay reports a hash other than the signed spend's (test hook). Expect: OPERATOR_REVIEW, the signed
                     hex kept under the planned hash only, inputs reserved even after the spend is mined; after the resume
                     file, the mined planned spend is followed and RELEASED.
  uneconomic AMOUNT  the spend cannot pay its fee (test hook on the fee estimate). Expect: UNECONOMIC, no spend, inputs
                     reserved; after a restart without the hook the inputs are spent back and RELEASED.
  backoff AMOUNT     every re-broadcast is refused with a reason that can change (fee too low, test hook, 6 times). Expect:
                     growing delays between attempts, OPERATOR ATTENTION from the 5th, no replacement; then accepted,
                     RELEASED with the same spend.
"""
import sys
import time

import hv
import s16_review_9507ffa as s16
import s19_review_f6b3f44 as s19
import vey
from s16_review_9507ffa import log_lines, one_sided_refund, rstate, status

CASE = "s21-closure-0035"
s16.CASE = CASE
s19.CASE = CASE
LOSER = "bob"
HOLD = "-Dcairnport.test.recoveryHoldSec=45 -Dcairnport.test.recoveryHoldStep=sweep"
REC = "/home/vey/haveno/bob/cairnport/recover"


def flush(h):
    for url in (vey.NODE, vey.NODE_B):
        try:
            vey.daemon("flush_txpool", {"txids": [h]}, url=url)
        except Exception:
            pass
    return s19.where(h)


def absent(h):
    return s19.where(h) == {"node_a": "unknown", "node_b": "unknown"}


def block_without(hashes):
    """final0036: recovery steps run on new blocks. Flush any of the given spends that is in a pool, and mine one block
    only when none of them is (mining while one is in the pool confirms it; final0036 maxspends FAIL kept)."""
    present = [h for h in hashes if not absent(h)]
    for h in present:
        flush(h)
    if not present and all(absent(h) for h in hashes):
        hv.mine(1)
    return present


def restart(opts="", while_stopped=None):
    hv.node_cmd("stop", LOSER)
    hv.wait(lambda: not hv.hexec(f"pgrep -f '[a]ppDataDir=/home/vey/haveno/{LOSER} ' || true").strip(), "loser stopped", timeout=600, every=3)
    if while_stopped:
        while_stopped()
    hv.node_cmd("start", LOSER, "-Dcairnport.test.relayOnlyDeposit=taker" + (" " + opts if opts else ""))
    L = hv.Node(LOSER)
    L.ready(timeout=1800)
    return L


def reserved(L, tid):
    """The deposit inputs are still reserved (frozen) in the loser's wallet: none of them is spendable."""
    st = status(L, tid)
    return st["recovery_state"] not in ("RELEASED", "FINAL", "TRAPPED")


def resume(tid, why):
    hv.hexec(f"mkdir -p {REC} && printf '%s' {hv.shlex.quote(why)} > {REC}/{tid}.resume-recovery")


def part_invalid(amount):
    tag = "identical spend rejected as invalid twice (restart between), then a replacement"
    try:
        tid, n, L, spend = s19.lost_response(tag, amount, HOLD + " -Dcairnport.test.recoveryResubmitResult=invalid:1")
        gone = flush(spend)
        # -t0035 run: the spend came back after one flush (relayed again from a peer or the stem phase) and was mined, so
        # the recovery never saw it missing. Flush again whenever it reappears until the first rejection is logged.
        def rejected_or_reflush():
            done = log_lines(LOSER, "rejected as invalid", tid)
            if not done:
                block_without([spend])
            return done
        # final0036 FAIL kept: recovery steps run on a new block (or the 28-minute idle poll), so without mining nothing
        # happened. A block per check, mined only while the spend is out of the pools
        hv.wait(rejected_or_reflush, "first invalid rejection", timeout=1500, every=15, mine_each=0)
        st1 = status(L, tid)
        rec = hv.hexec(f"grep -h '^invalid[.]{spend}=' /home/vey/haveno/{LOSER}/cairnport-deposit-recovery.properties || true").strip()
        hv.log(CASE, f"{tag}: one rejection keeps the identical spend (no replacement) and the count is saved",
               st1["recovery_state"] == "SWEEP_SENT" and s19.cands(st1) == {k: [spend] for k in st1["recovery_spends"]} and rec.endswith("=1")
               and not log_lines(LOSER, "building a new spend", tid),
               {"where_after_flush": gone, "state": st1["recovery_state"], "saved_count": rec, "note": st1["recovery_note"][:200]})
        L = restart(HOLD + " -Dcairnport.test.recoveryResubmitResult=invalid:1")
        hv.wait(lambda: log_lines(LOSER, "building a new spend", tid), "replacement after the 2nd rejection", timeout=1200, every=15, mine_each=1)
        hv.wait(lambda: len(list(s19.cands(status(L, tid)).values())[0]) == 2 and rstate(L, tid) == "SWEEP_SENT", "replacement recorded and broadcast",
                timeout=900, every=6, mine_each=1)
        st = status(L, tid)
        new = list(st["recovery_spends"].values())[0]
        hv.log(CASE, f"{tag}: after the restart the saved count made the next rejection the 2nd; a replacement was built, the old spend stays a candidate",
               new != spend and list(s19.cands(st).values())[0] == [spend, new],
               {"old": spend, "new": new, "candidates": s19.cands(st), "where_new": s19.where(new)})
        hv.wait(lambda: rstate(L, tid) == "RELEASED", "RELEASED", timeout=3600, every=8, mine_each=1)
        st = status(L, tid)
        proof = s16.spend_proof(tag, tid, st)
        hv.log(CASE, f"{tag}: the replacement was mined and released; the old spend never was",
               proof[0]["spend_tx"] == new and s19.where(spend) == {"node_a": "unknown", "node_b": "unknown"},
               {"proof": proof, "old_where": s19.where(spend)})
    finally:
        s16.restart_nodes(s16.FLAG_NODES)


def part_maxspends(amount):
    tag = "every spend rejected as invalid: stop at 3 spends for operator review"
    opts = HOLD + " -Dcairnport.test.recoveryResubmitResult=invalid:99"
    try:
        tid, o, n, dropped_hash, dropped_hex, before = one_sided_refund(tag, "buyer", float(amount), "-Dcairnport.test.relayLoseResponse=3 " + opts)
        L = n["loser"]
        # 0036 (Code Reviewer R6): a resume file left from before this stop must not lift it
        resume(tid, "s21: stale file written before the review stop")
        hv.wait(lambda: log_lines(LOSER, "recovery holding", tid), "recovery reaches the spend step", timeout=1500, every=6, mine_each=1)
        flushed = []
        deadline = time.time() + 5400
        while rstate(L, tid) != "OPERATOR_REVIEW" and time.time() < deadline:
            st = status(L, tid)
            for h in (list(s19.cands(st).values()) or [[]])[0] + list(st.get("recovery_spends", {}).values()):
                if not absent(h):
                    flushed.append(h)
            block_without((list(s19.cands(st).values()) or [[]])[0] + list(st.get("recovery_spends", {}).values()))
            time.sleep(8)
        st = status(L, tid)
        c = list(s19.cands(st).values())[0]
        hv.log(CASE, f"{tag}: OPERATOR_REVIEW after 3 spends of the input; inputs stay reserved",
               st["recovery_state"] == "OPERATOR_REVIEW" and len(c) == 3 and "OPERATOR REVIEW" in st["recovery_note"],
               {"state": st["recovery_state"], "candidates": c, "note": st["recovery_note"][:240]})
        count = lambda: int(hv.hexec(f"grep -c 'Cairnport TEST: re-broadcast answered' /home/vey/haveno/{LOSER}/haveno.log || true").strip() or 0)
        n0 = count()
        # final0036b FAIL kept: steps run on new blocks, and none was mined here, so the review branch never ran during
        # the observation. Now 5 blocks over about 2 minutes (no spend is in a pool, so none can be mined)
        blocks = 0
        for _ in range(5):
            if not block_without(c):
                blocks += 1
            time.sleep(25)
        n1 = count()
        hv.log(CASE, f"{tag}: in review nothing is re-broadcast ({blocks} blocks of steps)", n1 == n0 and blocks >= 3 and rstate(L, tid) == "OPERATOR_REVIEW",
               {"attempts_before": n0, "after": n1, "blocks": blocks})
        stale = hv.hexec(f"ls {REC} | grep -c '{tid}.resume-recovery.stale-' || true").strip()
        hv.log(CASE, f"{tag}: a resume file older than the stop is set aside, not applied (review R6)",
               stale not in ("", "0") and rstate(L, tid) == "OPERATOR_REVIEW", {"stale_files": stale, "state": rstate(L, tid)})
        # written while the node is stopped, so the test hooks cannot send the trade back to review after the resume
        L = restart(while_stopped=lambda: resume(tid, "s21: operator checked the three spends; none is on chain"))
        hv.wait(lambda: rstate(L, tid) == "RELEASED", "resumed and RELEASED", timeout=3600, every=8, mine_each=1)
        st = status(L, tid)
        proof = s16.spend_proof(tag, tid, st)
        hv.log(CASE, f"{tag}: after the operator's resume, one recorded spend was mined and released; no 4th spend",
               len(list(s19.cands(st).values())[0]) == 3 and proof[0]["spend_tx"] in c and bool(hv.hexec(f"ls {REC} | grep -c {tid}.resume-recovery.applied || true").strip() not in ("", "0")),
               {"proof": proof, "candidates": s19.cands(st)})
    finally:
        s16.restart_nodes(s16.FLAG_NODES)


def part_mismatch(amount):
    tag = "relayed hash differs from the signed spend"
    try:
        tid, o, n, dropped_hash, dropped_hex, before = one_sided_refund(tag, "buyer", float(amount), "-Dcairnport.test.recoveryRelayHashMismatch=true")
        L = n["loser"]
        hv.wait(lambda: rstate(L, tid) == "OPERATOR_REVIEW", "OPERATOR_REVIEW", timeout=1800, every=6, mine_each=1)
        st = status(L, tid)
        planned = list(st["recovery_spends"].values())[0]
        c = list(s19.cands(st).values())[0]
        props = hv.hexec(f"cat /home/vey/haveno/{LOSER}/cairnport-deposit-recovery.properties")
        rec = next((ln.replace("\\", "").partition("=")[2] for ln in props.splitlines() if ln.replace("\\", "").startswith(tid + "=")), "")
        hexes = rec.split(";")[5] if rec.count(";") >= 6 else ""
        hv.log(CASE, f"{tag}: OPERATOR_REVIEW; the signed hex is filed under the planned hash only; the relayed hash is only a candidate",
               st["recovery_state"] == "OPERATOR_REVIEW" and len(c) == 2 and c[0] == planned and hexes.startswith(planned + "=") and hexes.count("=") == 1,
               {"planned": planned, "candidates": c, "hex_keys": [h.split("=")[0] for h in hexes.split(",") if h], "note": st["recovery_note"][:200]})
        hv.mine(15)
        time.sleep(30)
        st = status(L, tid)
        hv.log(CASE, f"{tag}: the planned spend is mined but recovery stays in review; inputs stay reserved",
               isinstance(s19.where(planned)["node_a"], int) and st["recovery_state"] == "OPERATOR_REVIEW", {"where": s19.where(planned), "state": st["recovery_state"]})
        resume(tid, "s21: operator matched the mined spend to the signed one")
        hv.wait(lambda: rstate(L, tid) == "RELEASED", "resumed and RELEASED", timeout=3600, every=8, mine_each=1)
        st = status(L, tid)
        proof = s16.spend_proof(tag, tid, st)
        hv.log(CASE, f"{tag}: after the resume the mined planned spend is followed and released", proof[0]["spend_tx"] == planned, {"proof": proof})
    finally:
        s16.restart_nodes(s16.FLAG_NODES)


def part_uneconomic(amount):
    tag = "spend cannot pay its fee"
    try:
        tid, o, n, dropped_hash, dropped_hex, before = one_sided_refund(tag, "buyer", float(amount), "-Dcairnport.test.recoveryDryRunError=fee_exceeds_the_input")
        L = n["loser"]
        hv.wait(lambda: rstate(L, tid) == "UNECONOMIC", "UNECONOMIC", timeout=1800, every=6, mine_each=1)
        st = status(L, tid)
        hv.log(CASE, f"{tag}: UNECONOMIC; no spend made; inputs stay reserved; the deposit stays valid",
               st["recovery_state"] == "UNECONOMIC" and not st["recovery_spends"] and "inputs reserved" in st["recovery_note"],
               {"state": st["recovery_state"], "note": st["recovery_note"][:200]})
        hv.mine(3)
        time.sleep(20)
        hv.log(CASE, f"{tag}: it stays UNECONOMIC on later steps", rstate(L, tid) == "UNECONOMIC", {"state": rstate(L, tid)})
        L = restart()
        hv.wait(lambda: rstate(L, tid) == "RELEASED", "spent back and RELEASED once the fee can be paid", timeout=3600, every=8, mine_each=1)
        st = status(L, tid)
        hv.log(CASE, f"{tag}: once the spend can pay its fee (hook removed), the inputs are spent back and released", len(st["recovery_spends"]) == 1,
               {"spends": st["recovery_spends"], "proof": s16.spend_proof(tag, tid, st)})
    finally:
        s16.restart_nodes(s16.FLAG_NODES)


def part_backoff(amount):
    tag = "identical spend refused (fee too low) 6 times"
    try:
        tid, n, L, spend = s19.lost_response(tag, amount, HOLD + " -Dcairnport.test.recoveryResubmitResult=notaccepted:6 -Dcairnport.test.recoveryBackoffMs=5000")
        flush(spend)
        def accepted_or_reflush():  # as in part_invalid: keep the spend out of the pools until the hook lets it through
            done = log_lines(LOSER, "broadcast again", tid)
            if not done:
                block_without([spend])
            return done
        hv.wait(accepted_or_reflush, "accepted after the refusals", timeout=2400, every=6, mine_each=0)
        lines = [ln for ln in log_lines(LOSER, "not accepted", tid).splitlines() if "retrying" in ln]
        delays = [int(ln.split("retrying in ")[1].split()[0]) for ln in lines if "retrying in " in ln]
        attention = [ln for ln in lines if "operator attention" in ln.lower()]
        hv.log(CASE, f"{tag}: 6 refusals, each retried after a growing delay (5 s doubling); operator attention from the 5th; no replacement",
               delays[:6] == [5, 10, 20, 40, 80, 160] and len(attention) >= 2 and not log_lines(LOSER, "building a new spend", tid),
               {"delays_s": delays, "attention_lines": len(attention)})
        s19.released_one_spend(tag, L, tid, spend)
    finally:
        s16.restart_nodes(s16.FLAG_NODES)


if __name__ == "__main__":
    part, amount = sys.argv[1], sys.argv[2]
    {"invalid": part_invalid, "maxspends": part_maxspends, "mismatch": part_mismatch, "uneconomic": part_uneconomic, "backoff": part_backoff}[part](amount)
