"""Scenario 6: reorganisation after the deposits have unlocked. Node A (Haveno's daemon) and node B are
partitioned; the deposits confirm on A past the threshold; node B mines a longer chain without them;
on reconnect A switches chains. Expect: the trade's settlement is suspended, deposits are no longer
treated as unlocked, the buyer cannot confirm payment; after the deposits are re-mined and reach the
stored threshold again, settlement resumes and the trade completes."""
import chain
import flow
import hv
import vey

pb = hv.pb
CASE = "s6-reorg"


def block_hash(h, url=vey.NODE):
    return vey.daemon("get_block_header_by_height", {"height": h}, url=url)["block_header"]["hash"]


def main(extra=6):
    """Run 4 partitioned only after the deposits were relayed, so node B had them too and its chain
    re-included them at the same height (kept as FAIL rows). From run 5 the nodes are partitioned BEFORE
    the offer is taken, so node B never sees the deposits, and the fork point, old tip and new tip are
    recorded and the detached blocks counted (as review fix 1 asks of the wallet-level test)."""
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    offer = flow.post_offer(bob, 6.45)
    chain.partition(True)
    try:
        anc_h = vey.height() - 1
        anc = block_hash(anc_h)
        hv.log(CASE, "partitioned before the take; common ancestor recorded", anc == block_hash(anc_h, vey.NODE_B),
               {"ancestor_height": anc_h, "ancestor_hash": anc})
        tid = flow.take_offer(alice, offer.id).trade_id
        hv.log(CASE, "trade started", True, {"trade": tid})
        t = flow.until(alice, tid, "is_deposits_published", "deposits published", timeout=900, mine_each=0)
        deps = [t.maker_deposit_tx_id, t.taker_deposit_tx_id]
        hv.wait(lambda: all(isinstance(chain.tx_where(d), int) for d in deps), "deposits mined on A", timeout=600, every=2, mine_each=1)
        t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked on A", timeout=1200)
        req = (hv.safety_state("alice", tid) or {}).get("requiredConfirmations")
        old_h = vey.height() - 1
        old_tip = block_hash(old_h)
        a_chain = {h: block_hash(h) for h in range(anc_h + 1, old_h + 1)}
        hv.log(CASE, "deposits unlocked on node A before the reorg; node B has not seen them", 
               all(chain.tx_where(d, vey.NODE_B) == "unknown" for d in deps),
               {"deposit_heights": [chain.tx_where(d) for d in deps], "old_tip": [old_h, old_tip], "required": req,
                "on_b": [chain.tx_where(d, vey.NODE_B) for d in deps]})
        hb = chain.mine_on(vey.NODE_B, (old_h - anc_h) + extra)
        hv.log(CASE, "node B mined a longer chain without the deposits", True, {"height_b": hb})
    finally:
        chain.partition(False)
    hv.wait(lambda: chain.tops_equal() and vey.height() >= hb, "node A switched to node B's chain", timeout=300, every=2)
    new_h = vey.height() - 1
    detached = sum(1 for h, x in a_chain.items() if block_hash(h) != x)
    hv.log(CASE, "node A reorganised onto node B's chain; accepted blocks detached",
           detached == len(a_chain) and old_tip != block_hash(old_h),
           {"ancestor": [anc_h, anc], "old_tip": [old_h, old_tip], "new_tip": [new_h, block_hash(new_h)],
            "detached": detached, "deposits_now": [chain.tx_where(d) for d in deps]})
    try:
        # Haveno polls a trade wallet less often once deposits are final; allow for one slow poll
        hv.wait(lambda: all((hv.safety_state(k, tid) or {}).get("settlementSuspended") for k in ("alice", "bob")), "settlement suspended", timeout=900, every=5)
        ok = True
    except TimeoutError:
        ok = False
    st = {k: {x: (hv.safety_state(k, tid) or {}).get(x) for x in ("settlementSuspended", "suspendReason")} for k in ("alice", "bob")}
    hv.log(CASE, "both parties suspend settlement after the reorg", ok, st)
    t = alice.trade(tid)
    # Haveno's trade phase never moves backwards, so is_deposits_unlocked stays true; the guard blocks settlement
    # instead (run 8 asserted the phase and failed; kept). Recorded as OBSERVED from patch 0011.
    hv.log(CASE, "trade phase after the reorg (Haveno phases are monotonic; guard blocks settlement)", None, flow.summary(t))
    try:
        alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid), retries=1)
        hv.log(CASE, "buyer cannot confirm payment while suspended", False, "accepted")
    except hv.grpc.RpcError as e:
        hv.log(CASE, "buyer cannot confirm payment while suspended", True, e.details()[:200])
    # deposits return to A's pool from the orphaned blocks; mine them again
    for d in deps:
        if chain.tx_where(d) == "unknown":
            hv.log(CASE, f"deposit {d[:12]} missing after reorg", None, "not in pool or chain")
    hv.wait(lambda: all(isinstance(chain.tx_where(d), int) for d in deps), "deposits re-mined", timeout=900, every=3, mine_each=1)
    # run 8 waited on is_deposits_unlocked, which never went false, so its "resumes" row passed without a suspension
    # (kept). Wait for the guard itself to resume after the required confirmations in the new chain.
    try:
        hv.wait(lambda: not any((hv.safety_state(k, tid) or {}).get("settlementSuspended") for k in ("alice", "bob")),
                "settlement resumed", timeout=2400, every=6, mine_each=1)
    except TimeoutError:
        pass
    st = {k: {x: (hv.safety_state(k, tid) or {}).get(x) for x in ("settlementSuspended", "events")} for k in ("alice",)}
    resumed = any("settlement resumed" in e for e in (st["alice"]["events"] or []))
    hv.log(CASE, "settlement resumes after re-confirmation", ok and resumed and not st["alice"]["settlementSuspended"],
           {"deposit_heights": [chain.tx_where(d) for d in deps], "events": (st["alice"]["events"] or [])[-6:]})
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment", timeout=900, mine_each=0)
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
    t = flow.until(alice, tid, "is_payout_published", "payout", timeout=1200)
    flow.payout_check(CASE, t)
    hv.log(CASE, "trade completes after reorg", True, flow.summary(t))


if __name__ == "__main__":
    main()
