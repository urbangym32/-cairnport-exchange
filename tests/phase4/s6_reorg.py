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


def main(extra=6):
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid = flow.take_offer(alice, flow.post_offer(bob, 6.41).id).trade_id
    hv.log(CASE, "trade started", True, {"trade": tid})
    t = flow.until(alice, tid, "is_deposits_published", "deposits published", timeout=900, mine_each=0)
    deps = [t.maker_deposit_tx_id, t.taker_deposit_tx_id]
    hv.wait(lambda: all(chain.tx_where(d) == "pool" or isinstance(chain.tx_where(d), int) for d in deps), "deposits on node A", timeout=300, every=3)
    pre = vey.height()
    chain.partition(True)
    hv.log(CASE, "node A and node B partitioned", True, {"height": pre})
    try:
        hv.wait(lambda: all(isinstance(chain.tx_where(d), int) for d in deps), "deposits mined on A", timeout=600, every=2, mine_each=1)
        t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked on A", timeout=1200)
        req = (hv.safety_state("alice", tid) or {}).get("requiredConfirmations")
        ha = vey.height()
        hv.log(CASE, "deposits unlocked on node A before the reorg", True,
               {"deposit_heights": [chain.tx_where(d) for d in deps], "height_a": ha, "required": req})
        hb = chain.mine_on(vey.NODE_B, (ha - pre) + extra)
        hv.log(CASE, "node B mined a longer chain without the deposits", True, {"height_b": hb, "reorg_depth": ha - pre})
    finally:
        chain.partition(False)
    hv.wait(lambda: chain.tops_equal() and vey.height() >= hb, "node A switched to node B's chain", timeout=300, every=2)
    hv.log(CASE, "node A reorganised onto node B's chain", True, {"deposits_now": [chain.tx_where(d) for d in deps]})
    try:
        hv.wait(lambda: all((hv.safety_state(k, tid) or {}).get("settlementSuspended") for k in ("alice", "bob")), "settlement suspended", timeout=300, every=5)
        ok = True
    except TimeoutError:
        ok = False
    st = {k: {x: (hv.safety_state(k, tid) or {}).get(x) for x in ("settlementSuspended", "suspendReason")} for k in ("alice", "bob")}
    hv.log(CASE, "both parties suspend settlement after the reorg", ok, st)
    t = alice.trade(tid)
    hv.log(CASE, "deposits no longer treated as unlocked", not t.is_deposits_unlocked, flow.summary(t))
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
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked again", timeout=1500)
    st = {k: {x: (hv.safety_state(k, tid) or {}).get(x) for x in ("settlementSuspended", "events")} for k in ("alice",)}
    hv.log(CASE, "settlement resumes after re-confirmation", not st["alice"]["settlementSuspended"],
           {"deposit_heights": [chain.tx_where(d) for d in deps], "events": (st["alice"]["events"] or [])[-6:]})
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment", timeout=900, mine_each=0)
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
    t = flow.until(alice, tid, "is_payout_published", "payout", timeout=1200)
    flow.payout_check(CASE, t)
    hv.log(CASE, "trade completes after reorg", True, flow.summary(t))


if __name__ == "__main__":
    main()
