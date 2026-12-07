"""Phase 5 trade 1: end-to-end FCMP++ compatibility check (Dave's gate). Buyer (alice) and seller (bob) fund the
2-of-3 multisig escrow, the payout is signed with the three-message FCMP++ flow (seller proposes, buyer or arbitrator
co-signs, seller completes and submits), both receive the agreed amounts after unlock, and the transaction data of
both deposits and the payout must show FCMP++ (rct type 7, an fcmp_pp proof, no ring members). If any of them is in
the older format the script stops with FORMAT_STOP and the other 49 trades must not run."""
import os
import sys
import p5
hv, pb, flow = p5.hv, p5.pb, p5.flow
CASE = "t1-fcmp-compat"


def check_format(what, txid):
    facts = p5.fcmp_facts(txid)
    ok = p5.is_fcmp(facts)
    hv.log(CASE, f"{what} {txid[:16]}… is FCMP++ in the transaction data", ok, facts,
           {"rct_type": 7, "fcmp_pp_proof": True, "clsag_present": False, "ring_sizes": "all 0"})
    if not ok:
        hv.log(CASE, "FORMAT_STOP: a trade transaction is not FCMP++; trades 2-50 must not run", False, facts)
        sys.exit(2)
    return facts


def main():
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    hf = p5.vey.daemon("hard_fork_info")
    hv.log(CASE, "chain is on rule set 18 (FCMP++ only)", hf.get("version") == 18, {"version": hf.get("version"), "height": p5.vey.height()}, 18)
    before = {k: int(n[k].balances().balance) for k in ("alice", "bob")}
    # a distinct amount per run: Haveno refuses to take a second offer of the same amount while one is open
    offer = flow.post_offer(bob, float(os.environ.get("T1_AMOUNT", "10")))
    hv.log(CASE, "seller posted offer", True, {"id": offer.id, "amount": int(offer.amount) / hv.ATOMIC})
    t = flow.take_offer(alice, offer.id)
    tid = t.trade_id
    hv.log(CASE, "buyer took offer", True, {"trade": tid})
    t = flow.until(alice, tid, "is_deposits_published", "deposits published", timeout=900)
    check_format("maker deposit", t.maker_deposit_tx_id)
    check_format("taker deposit", t.taker_deposit_tx_id)
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    hv.log(CASE, "escrow funded and unlocked", True, flow.summary(t))
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    hv.log(CASE, "buyer confirmed payment sent (no payout tx in FCMP++ mode)", True)
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=600, mine_each=0)
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
    hv.log(CASE, "seller confirmed payment received (seller proposes the FCMP++ payout)", True)
    t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
    hv.log(CASE, "payout published by the seller after the three-message signing", True, flow.summary(t))
    check_format("payout", t.payout_tx_id)
    flow.payout_check(CASE, t)
    for k in ("alice", "bob", "arbitrator"):
        st = hv.safety_state(k, tid)
        hv.log(CASE, f"{k} guard record", None, st and {x: st.get(x) for x in ("payouts", "recoveryRequired", "settlementSuspended")})
    t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
    after = {k: int(n[k].balances().balance) for k in ("alice", "bob")}
    hv.log(CASE, "buyer and seller balances moved by the trade", after["alice"] > before["alice"] and after["bob"] < before["bob"],
           {k: (after[k] - before[k]) / hv.ATOMIC for k in after})
    hv.log(CASE, "trade 1 completes", True, flow.summary(t))
    return tid


if __name__ == "__main__":
    print(main())
