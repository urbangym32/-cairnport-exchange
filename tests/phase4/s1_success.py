"""Scenario 1: successful trade (buyer, seller, arbitrator), checking guard records and payout amounts."""
import flow
import hv

pb = hv.pb
CASE = "s1-success"


def finish(n, tid):
    alice, bob = n["alice"], n["bob"]
    t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
    hv.log(CASE, "payout published", True, flow.summary(t))
    flow.payout_check(CASE, t)
    for k in ("alice", "bob", "arbitrator"):
        st = hv.safety_state(k, tid)
        hv.log(CASE, f"{k} guard record", None, st and {x: st.get(x) for x in ("payouts", "recoveryRequired", "settlementSuspended", "requiredConfirmations")})
    t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
    hv.log(CASE, "trade completes", True, flow.summary(t))


def main():
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    before = {k: int(n[k].balances().balance) for k in ("alice", "bob")}
    offer = flow.post_offer(bob, 10)
    hv.log(CASE, "seller posted offer", True, {"id": offer.id, "amount": int(offer.amount) / hv.ATOMIC})
    t = flow.take_offer(alice, offer.id)
    tid = t.trade_id
    hv.log(CASE, "buyer took offer", True, {"trade": tid})
    flow.until(alice, tid, "is_deposits_published", "deposits published", timeout=900)
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    req = {k: (hv.safety_state(k, tid) or {}).get("requiredConfirmations") for k in ("alice", "bob")}
    hv.log(CASE, "required deposit confirmations recorded by both parties", all(req.values()), req)
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    hv.log(CASE, "buyer confirmed payment sent", True)
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=600, mine_each=0)
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
    hv.log(CASE, "seller confirmed payment received", True)
    t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
    hv.log(CASE, "payout published", True, flow.summary(t))
    flow.payout_check(CASE, t)
    for k in ("alice", "bob", "arbitrator"):
        st = hv.safety_state(k, tid)
        hv.log(CASE, f"{k} guard record", None, st and {x: st.get(x) for x in ("payouts", "recoveryRequired", "settlementSuspended", "requiredConfirmations")})
    t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
    after = {k: int(n[k].balances().balance) for k in ("alice", "bob")}
    hv.log(CASE, "buyer and seller balances moved by the trade", after["alice"] > before["alice"] and after["bob"] < before["bob"],
           {k: (after[k] - before[k]) / hv.ATOMIC for k in after})
    hv.log(CASE, "trade completes", True, flow.summary(t))
    return tid


if __name__ == "__main__":
    print(main())
