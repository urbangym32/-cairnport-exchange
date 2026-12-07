#!/usr/bin/env python3
"""s17: targeted regression tests for the review of 8972622 (Haveno 0032, tools/recover_trapped.py). Isolated testnet only.

  depth slow AMOUNT   finding 1, release step: the spend is buried (SWEEP_CONFIRMED) and the release step is held; meanwhile
                      a reorg removes the spend and it is mined again shallower. Expect: not released at the shallow depth
                      (back to SWEEP_SENT), released only once the spend is again at the required depth.
  depth fail AMOUNT   finding 1, retry: as above, but the release attempt fails (injected) and the reorg happens before the
                      retry. Expect: the retry sees the shallow depth and goes back to SWEEP_SENT; released only at depth.
  halt AMOUNT         finding 3: Haveno is halted right after it broadcasts the recovery spend. Expect: the spend's hash is
                      already recorded; after a restart recovery follows that same spend to RELEASED, no second spend.
  toolauth            finding 4: the recovery tool's wallet-rpc refuses requests without its login.
(finding 2 is tests/test_recover_trapped.py, mocked)

The required depth is raised to 40 for the depth runs (-Dcairnport.recoveryConfirmations), so a spend mined again after the
reorg is clearly below it while mining overshoots a few blocks per call.
"""
import json
import sys
import time

import chain
import hv
import s16_review_9507ffa as s16
import vey
from s16_review_9507ffa import converge, log_lines, mine_on, one_sided_refund, rstate, spend_proof, status, tx_full
from s15_fee_review import chain_height

CASE = "s17-review-8972622"
s16.CASE = CASE  # helpers from s16 log under this case
NEED = 40
TOOL = "/home/vey/haveno/tools/recover_trapped.py"


def depth_of(h):
    t = tx_full(vey.NODE, h)
    return (chain_height() - t["height"]) if t and t["height"] else None


def part_depth(variant, amount):
    tag = f"release depth after reorg ({variant})"
    hold = 420
    opts = (f"-Dcairnport.recoveryConfirmations={NEED} -Dcairnport.test.recoveryHoldSec={hold} "
            f"-Dcairnport.test.recoveryHoldStep=sweep,rescan")
    if variant == "fail":
        opts += " -Dcairnport.test.recoveryRescanFailures=1"
    loser = "bob"
    try:
        tid, o, n, dropped_hash, dropped_hex, before = one_sided_refund(tag, "buyer", float(amount), opts)
        L = n["loser"]
        hv.wait(lambda: log_lines(loser, "before sweep", tid), "recovery reaches the spend step (held)", timeout=1200, every=6, mine_each=1)
        chain.partition(True)
        fork_h = chain_height()
        hv.wait(lambda: rstate(L, tid) == "SWEEP_SENT", "recovery spend sent (to node A only)", timeout=900, every=6)
        spend = list(status(L, tid)["recovery_spends"].values())[0]
        while not log_lines(loser, "before rescan", tid):
            mine_on(vey.NODE, 1)
            time.sleep(3)
            if chain_height() > fork_h + 150:
                break
        t_hold = time.time()
        st = status(L, tid)
        hv.log(CASE, f"{tag}: spend buried {NEED}+ on node A; SWEEP_CONFIRMED, release step held", st["recovery_state"] == "SWEEP_CONFIRMED",
               {"spend": spend, "depth_on_a": depth_of(spend), "status_note": st["recovery_note"]})
        a_h = chain_height()
        hb = mine_on(vey.NODE_B, (a_h - fork_h) + 6)
        chain.partition(False)
        conv = converge()
        sp = tx_full(vey.NODE, spend)
        hv.log(CASE, f"{tag}: node B's longer chain without the spend replaced node A's; the spend is back in the pool",
               conv and sp is not None and sp["height"] is None, {"node_b_height": hb, "spend_now": sp})
        mine_on(vey.NODE, 1)  # the spend is mined again, shallow
        hv.wait(lambda: depth_of(spend) is not None, "spend mined again", timeout=300, every=5, mine_each=0)
        d0 = depth_of(spend)
        hv.log(CASE, f"{tag}: the spend is confirmed again but below the required depth", d0 is not None and d0 < NEED,
               {"depth": d0, "required": NEED, "height": tx_full(vey.NODE, spend)["height"]})
        # wait out the hold without mining, so the step resumes while the spend is still shallow
        time.sleep(max(0, hold + 25 - (time.time() - t_hold)))
        seen = []
        if variant == "fail":
            failed = log_lines(loser, "injected daemon failure", tid) or hv.hexec(f"grep -h 'injected daemon failure' /home/vey/haveno/{loser}/haveno.log | tail -1")
            s1 = rstate(L, tid)
            seen.append(s1)
            hv.log(CASE, f"{tag}: the release attempt failed (injected); not released (SWEEP_CONFIRMED, or SWEEP_SENT if a poll already retried)", s1 in ("SWEEP_CONFIRMED", "SWEEP_SENT") and bool(failed),
                   {"state": s1, "log": failed[:300]})
            if s1 == "SWEEP_CONFIRMED":
                mine_on(vey.NODE, 1)  # the retry runs on the next block (or the next poll)
            if s1 == "SWEEP_CONFIRMED":
                hv.wait(lambda: rstate(L, tid) != "SWEEP_CONFIRMED", "retry", timeout=600, every=5)
        s2 = rstate(L, tid)
        seen.append(s2)
        st = status(L, tid)
        d1 = depth_of(spend)
        # "fail": the retry may find the shallow depth either in its own recheck ("before release") or, when a poll already
        # moved it back to SWEEP_SENT and it was confirmed again, in the release step ("at release time"); both are the 0032 checks
        # (-fee0033b required the first wording only and is kept as FAIL)
        want_notes = ("before release", "at release time") if variant == "fail" else ("at release time",)
        hv.log(CASE, f"{tag}: not released at depth {d1} < {NEED}; back to SWEEP_SENT",
               s2 == "SWEEP_SENT" and any(w in st["recovery_note"] for w in want_notes) and d1 is not None and d1 < NEED,
               {"state": s2, "depth": d1, "note": st["recovery_note"], "log": log_lines(loser, "not released", tid)[-400:]})
        # release only at the required depth (Code Reviewer D: the depth read after RELEASED is seen only bounds it from
        # above). Sample the state and depth before each mining call, and derive the chain height at the moment of release
        # from the record's update time and the block timestamps.
        samples = []
        for _ in range(200):
            s_ = rstate(L, tid)
            d_ = depth_of(spend)
            samples.append((s_, d_))
            seen.append(s_)
            if s_ == "RELEASED":
                break
            mine_on(vey.NODE, 1)
            time.sleep(6)
        st = status(L, tid)
        proof = spend_proof(tag, tid, st)
        t_rel = int(st["recovery_updated_ms"]) // 1000
        sh = tx_full(vey.NODE, spend)["height"]
        top_at = sh
        for h in range(sh, chain_height()):
            if vey.daemon("get_block_header_by_height", {"height": h})["block_header"]["timestamp"] <= t_rel:
                top_at = h
            else:
                break
        rel_depth = top_at + 1 - sh
        early = [x for x in samples if x[0] == "RELEASED" and x[1] is not None and x[1] < NEED]
        hv.log(CASE, f"{tag}: RELEASED only once the spend was again {NEED}+ deep on the new chain",
               rel_depth >= NEED and not early and proof[0]["spend_tx"] == spend,
               {"depth_at_release_from_block_times": rel_depth, "required": NEED, "released_at_ms": st["recovery_updated_ms"],
                "last_samples": samples[-4:], "released_while_shallow": early, "spend": proof[0]["spend_tx"], "states_seen": sorted(set(seen))})
    finally:
        try:
            chain.partition(False)
        except Exception:
            pass
        s16.restart_nodes(s16.FLAG_NODES)


def part_halt(amount):
    tag = "halt right after broadcasting the recovery spend"
    loser = "bob"
    try:
        tid, o, n, dropped_hash, dropped_hex, before = one_sided_refund(tag, "buyer", float(amount), "-Dcairnport.test.haltAfterRelay=true")
        hv.wait(lambda: log_lines(loser, "halting the JVM", tid), "Haveno halted after the broadcast", timeout=1500, every=6, mine_each=1)
        line = log_lines(loser, "halting the JVM", tid)
        halted_hash = line.split("recovery spend ")[1].split()[0]
        time.sleep(10)
        alive = hv.hexec(f"kill -0 $(cat /home/vey/haveno/{loser}.pid) 2>/dev/null && echo alive || echo dead").strip()
        rec = hv.hexec(f"grep -h '^{tid.replace('-', '[-]')}=' /home/vey/haveno/{loser}/cairnport-deposit-recovery.properties || true").strip()
        hv.log(CASE, f"{tag}: the process died right after the broadcast; the spend's hash was saved before it",
               alive == "dead" and halted_hash in rec and "SWEEP_SENT" in rec,
               {"process": alive, "halted_after_relaying": halted_hash, "saved_record": rec[:300], "on_daemon": tx_full(vey.NODE, halted_hash)})
        hv.node_cmd("kill", loser)
        time.sleep(5)
        hv.node_cmd("start", loser, "-Dcairnport.test.relayOnlyDeposit=taker")
        L = hv.Node(loser)
        L.ready(timeout=900)
        hv.wait(lambda: rstate(L, tid) == "RELEASED", "RELEASED after the restart", timeout=3600, every=8, mine_each=1)
        st = status(L, tid)
        proof = spend_proof(tag, tid, st)
        hv.log(CASE, f"{tag}: after the restart recovery followed the same spend to RELEASED; no second spend, no unknown-transaction stop",
               list(st["recovery_spends"].values()) == [halted_hash] and proof[0]["spend_tx"] == halted_hash
               and not log_lines(loser, "not a recorded spend", tid),
               {"recorded": st["recovery_spends"], "halted_hash": halted_hash, "status_note": st["recovery_note"]})
    finally:
        s16.restart_nodes(s16.FLAG_NODES)


def part_toolauth():
    wallet = hv.hexec("ls /home/vey/haveno/arbitrator/vey_testnet/wallet/ | grep '^xmr_trade_' | grep -v '\\.' | head -1").strip()
    hv.sh("docker cp tool_auth_check.py cairnport-vey-testnet-haveno-1:/home/vey/haveno/tools/tool_auth_check.py")
    out = hv.hexec(f"cd /tmp && {hv.tool_pw_env()} python3 /home/vey/haveno/tools/tool_auth_check.py {TOOL} /home/vey/haveno/arbitrator/vey_testnet/wallet/{wallet} 2>&1 | tail -1")
    try:
        res = json.loads(out)
    except Exception:
        res = {"raw": out[-400:]}
    hv.log(CASE, "recovery tool: wallet-rpc refuses requests without its login (401), the login is not on the command line, its config file is deleted",
           res.get("ok") is True, {k: v for k, v in res.items() if k != "ok"}, note=f"escrow wallet copy: {wallet}")


if __name__ == "__main__":
    part = sys.argv[1]
    if part == "depth":
        part_depth(sys.argv[2], sys.argv[3])
    elif part == "halt":
        part_halt(sys.argv[2])
    elif part == "toolauth":
        part_toolauth()
