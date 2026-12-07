#!/usr/bin/env python3
"""s19: targeted regression tests for the review of f6b3f44 (Haveno 0033). Isolated testnet only.

  lost AMOUNT      the daemon accepts the recovery spend but the response is lost (test hook: relay, then throw). Expect: the
                   spend stays recorded with its signed hex, no replacement is built, the same spend reaches RELEASED.
  restart AMOUNT   as lost, then Haveno is killed and the spend is flushed from both pools while it is down (the daemon
                   "forgot" it). Expect: after the restart the IDENTICAL signed spend (same hash, from the saved hex) is
                   broadcast again and released; still one spend.
  delayed AMOUNT   nodes partitioned; the response is lost; the spend is moved to node B only (flushed from node A, which
                   Haveno uses) and every re-broadcast to node A fails (test hook). Node B mines the spend. Expect: while
                   Haveno cannot see it, it keeps retrying the identical spend and builds no replacement; after the
                   partition heals the spend appears mined and is released; one spend.
  durable AMOUNT   the save of the spend record right before broadcasting fails once (disk full, test hook), and the first
                   two wallet updates fail. Expect: that planned spend is NOT broadcast; state reloaded from disk; the next
                   step records and broadcasts one spend; the failed wallet updates are retried until saved; RELEASED;
                   after a restart the state read from disk is the same.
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

CASE = "s19-review-f6b3f44"
s16.CASE = CASE
LOSER = "bob"  # the buyer's deposit is dropped (relayOnlyDeposit=taker): bob (maker, buyer) recovers


def cands(st):
    return {k: v.split(",") for k, v in (st.get("recovery_candidates") or {}).items()}


def where(h):
    return {"node_a": chain.tx_where(h, vey.NODE), "node_b": chain.tx_where(h, vey.NODE_B)}


def released_one_spend(tag, L, tid, spend):
    hv.wait(lambda: rstate(L, tid) == "RELEASED", "RELEASED", timeout=3600, every=8, mine_each=1)
    st = status(L, tid)
    proof = spend_proof(tag, tid, st)
    c = cands(st)
    hv.log(CASE, f"{tag}: RELEASED with the same spend; one spend ever signed for the input; no replacement built",
           list(st["recovery_spends"].values()) == [spend] and all(v == [spend] for v in c.values()) and proof[0]["spend_tx"] == spend
           and not log_lines(LOSER, "building a new spend", tid),
           {"recorded": st["recovery_spends"], "candidates": c, "spend": spend, "note": st["recovery_note"]})
    return st


def lost_response(tag, amount, opts):
    tid, o, n, dropped_hash, dropped_hex, before = one_sided_refund(tag, "buyer", float(amount), "-Dcairnport.test.relayLoseResponse=1 " + opts)
    L = n["loser"]
    if "recoveryHoldStep" in opts:
        # mine only until the recovery holds at the spend step, then stop mining so the spend stays unmined in the pools
        hv.wait(lambda: log_lines(LOSER, "recovery holding", tid), "recovery reaches the spend step (held)", timeout=1500, every=6, mine_each=1)
    hv.wait(lambda: log_lines(LOSER, "dropping the response", tid), "daemon accepted the spend, response dropped", timeout=1500, every=6,
            mine_each=0 if "recoveryHoldStep" in opts else 1)
    st = status(L, tid)
    spend = list(st["recovery_spends"].values())[0]
    hv.log(CASE, f"{tag}: after the lost response the spend stays recorded (SWEEP_SENT, signed hex saved), the error is noted, no replacement",
           st["recovery_state"] == "SWEEP_SENT" and st["recovery_signed_saved"] is True
           # the note can already be overwritten by the next step ("not confirmed (in the pool)"; -final0033 FAIL kept): check the log
           and ("returned an error" in st["recovery_note"] or bool(log_lines(LOSER, "returned an error", tid)))
           and cands(st) == {k: [spend] for k in st["recovery_spends"]},
           {"state": st["recovery_state"], "spend": spend, "signed_saved": st["recovery_signed_saved"], "note": st["recovery_note"][:200],
            "where": where(spend)})
    return tid, n, L, spend


def part_lost(amount):
    tag = "accepted, response lost"
    try:
        tid, n, L, spend = lost_response(tag, amount, "")
        released_one_spend(tag, L, tid, spend)
    finally:
        s16.restart_nodes(s16.FLAG_NODES)


def part_restart(amount):
    tag = "accepted, response lost, restart, daemon forgot the spend"
    try:
        # held at the spend step and no mining after it, so the accepted spend is still unmined when Haveno is killed
        tid, n, L, spend = lost_response(tag, amount, "-Dcairnport.test.recoveryHoldSec=60 -Dcairnport.test.recoveryHoldStep=sweep")
        hv.node_cmd("kill", LOSER)
        time.sleep(5)
        for url in (vey.NODE, vey.NODE_B):
            vey.daemon("flush_txpool", {"txids": [spend]}, url=url)
        gone = where(spend)
        hv.log(CASE, f"{tag}: Haveno killed; the spend flushed from both pools (no daemon has it)", gone == {"node_a": "unknown", "node_b": "unknown"},
               {"where": gone})
        hv.node_cmd("start", LOSER, "-Dcairnport.test.relayOnlyDeposit=taker")
        L = hv.Node(LOSER)
        L.ready(timeout=900)
        hv.wait(lambda: log_lines(LOSER, "broadcast again", tid), "identical spend broadcast again after the restart", timeout=1200, every=6, mine_each=0)
        hv.log(CASE, f"{tag}: after the restart the identical signed spend (same hash, from the saved record) was broadcast again",
               chain.tx_where(spend, vey.NODE) != "unknown", {"log": log_lines(LOSER, "broadcast again", tid)[-300:], "where": where(spend)})
        released_one_spend(tag, L, tid, spend)
    finally:
        s16.restart_nodes(s16.FLAG_NODES)


def part_delayed(amount):
    tag = "accepted, response lost, spend visible only on another node"
    hold = "-Dcairnport.test.recoveryHoldSec=60 -Dcairnport.test.recoveryHoldStep=sweep -Dcairnport.test.recoveryResubmitFailures=100000"
    try:
        tid, o, n, dropped_hash, dropped_hex, before = one_sided_refund(tag, "buyer", 0.0 + float(amount), "-Dcairnport.test.relayLoseResponse=1 " + hold)
        L = n["loser"]
        hv.wait(lambda: log_lines(LOSER, "recovery holding", tid), "recovery reaches the spend step (held)", timeout=1500, every=6, mine_each=1)
        chain.partition(True)
        hv.wait(lambda: log_lines(LOSER, "dropping the response", tid), "spend accepted by node A, response dropped", timeout=900, every=5)
        spend = list(status(L, tid)["recovery_spends"].values())[0]
        hexes = vey.other(vey.NODE, "get_transactions", {"txs_hashes": [spend]}).get("txs", [])
        sent_b = vey.other(vey.NODE_B, "send_raw_transaction", {"tx_as_hex": hexes[0]["as_hex"], "do_not_relay": False}) if hexes else {}
        vey.daemon("flush_txpool", {"txids": [spend]}, url=vey.NODE)
        w0 = where(spend)
        hv.log(CASE, f"{tag}: the spend is now only on node B (partitioned); node A, which Haveno uses, does not have it",
               w0 == {"node_a": "unknown", "node_b": "pool"} and sent_b.get("status") == "OK", {"where": w0, "node_b_submit": sent_b.get("status")})
        fork_h = chain_height()
        # recovery steps run once per new block: a few blocks on node A (without the spend) make Haveno look while the spend
        # is invisible to it (the first run, -fee0033b, mined only on node B, so no step ran and nothing was retried)
        ha = mine_on(vey.NODE, 2)
        time.sleep(40)  # several Haveno polls while the spend is invisible to it
        hb = mine_on(vey.NODE_B, (ha - fork_h) + 12)  # node B's chain (with the spend) stays the longer one
        st = status(L, tid)
        ki = list(st["recovery_spends"].keys())[0]
        ki_a = vey.other(vey.NODE, "is_key_image_spent", {"key_images": [ki]})["spent_status"][0]
        retries = log_lines(LOSER, "re-broadcast of identical spend", tid)
        hv.log(CASE, f"{tag}: while invisible, Haveno retries the identical spend (failing), builds no replacement; node A sees the input unspent",
               st["recovery_state"] == "SWEEP_SENT" and cands(st) == {ki: [spend]} and ki_a == 0 and bool(retries)
               and not log_lines(LOSER, "building a new spend", tid),
               {"state": st["recovery_state"], "candidates": cands(st), "node_a_key_image_status": ki_a, "where": where(spend),
                "node_a_height": ha, "node_b_height": hb, "fork_height": fork_h, "retry_log": retries[-250:]})
        chain.partition(False)
        conv = converge()
        hv.log(CASE, f"{tag}: partition healed; node A follows node B's chain with the spend mined", conv and isinstance(chain.tx_where(spend, vey.NODE), int),
               {"where": where(spend)})
        released_one_spend(tag, L, tid, spend)
    finally:
        try:
            chain.partition(False)
        except Exception:
            pass
        s16.restart_nodes(s16.FLAG_NODES)


def part_durable(amount):
    tag = "state save fails before broadcasting; wallet updates fail"
    opts = "-Dcairnport.test.recoveryPersistFail=broadcasting -Dcairnport.test.recoveryPersistFailCount=1 -Dcairnport.test.recoveryWalletSaveFailures=2"
    try:
        tid, o, n, dropped_hash, dropped_hex, before = one_sided_refund(tag, "buyer", float(amount), opts)
        L = n["loser"]
        hv.wait(lambda: log_lines(LOSER, "NOT broadcast because the state could not be saved", tid), "save before broadcast failed", timeout=1500, every=6, mine_each=1)
        line = log_lines(LOSER, "NOT broadcast because the state could not be saved", tid)
        planned = line.split("planned spend ")[1].split()[0]
        hv.wait(lambda: rstate(L, tid) in ("SWEEP_SENT", "SWEEP_CONFIRMED", "RELEASED"), "spend recorded and broadcast on a later step", timeout=900, every=6, mine_each=1)
        st = status(L, tid)
        spend = list(st["recovery_spends"].values())[0]
        hv.log(CASE, f"{tag}: the planned spend whose record could not be saved was never broadcast; memory reloaded from disk; a later step recorded and broadcast one spend",
               chain.tx_where(planned, vey.NODE) == "unknown" and chain.tx_where(planned, vey.NODE_B) == "unknown" and spend != planned
               and bool(hv.hexec(f"grep -c 'state reloaded' /home/vey/haveno/{LOSER}/haveno.log || true").strip() not in ("", "0")),
               {"not_broadcast": planned, "where_not_broadcast": where(planned), "recorded": spend, "candidates": cands(st)})
        fails = log_lines(LOSER, "wallet update failed", tid)
        hv.wait(lambda: log_lines(LOSER, "wallet update retried and saved", tid), "wallet update retried", timeout=900, every=6, mine_each=1)
        hv.log(CASE, f"{tag}: the failed wallet updates were retried on later steps until saved",
               fails.count("injected wallet save failure") >= 2 and bool(log_lines(LOSER, "wallet update retried and saved", tid)),
               {"failures": fails.count("injected wallet save failure"), "retried": log_lines(LOSER, "wallet update retried and saved", tid)[-200:]})
        st = released_one_spend(tag, L, tid, spend)
        rec = hv.hexec(f"grep -h '^{tid.replace('-', '[-]')}=' /home/vey/haveno/{LOSER}/cairnport-deposit-recovery.properties || true").strip()
        hv.node_cmd("stop", LOSER)
        time.sleep(10)
        hv.node_cmd("start", LOSER, "-Dcairnport.test.relayOnlyDeposit=taker")
        L2 = hv.Node(LOSER)
        L2.ready(timeout=900)
        st2 = status(L2, tid)
        hv.log(CASE, f"{tag}: after a restart the state read from disk is the same (state, spend, candidates); no wallet update pending",
               st2["recovery_state"] in ("RELEASED", "FINAL") and st2["recovery_spends"] == st["recovery_spends"] and cands(st2) == cands(st)
               and st2["recovery_wallet_update_pending"] is False and spend in rec,
               {"before_restart": {k: st[k] for k in ("recovery_state", "recovery_spends")}, "after_restart": {k: st2[k] for k in ("recovery_state", "recovery_spends", "recovery_wallet_update_pending")},
                "saved_record": rec[:200]})
    finally:
        s16.restart_nodes(s16.FLAG_NODES)


if __name__ == "__main__":
    part, amount = sys.argv[1], sys.argv[2]
    {"lost": part_lost, "restart": part_restart, "delayed": part_delayed, "durable": part_durable}[part](amount)
