"""Scenario 2: dispute. Buyer marks payment sent, seller disputes, arbitrator rules for WINNER
(BUYER or SELLER, argv[1]). Checks the payout follows the ruling and the guard records show a single
dispute payout per escrow."""
import sys

import flow
import hv

pb = hv.pb


def main(winner="BUYER"):
    case = f"s2-dispute-{winner.lower()}"
    n = flow.nodes()
    alice, bob, arb = n["alice"], n["bob"], n["arbitrator"]
    offer = flow.post_offer(bob, 8)
    tid = flow.take_offer(alice, offer.id).trade_id
    hv.log(case, "trade started", True, {"trade": tid})
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=600, mine_each=0)
    bob.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
    hv.log(case, "seller opened dispute", True)
    hv.wait(lambda: any(d.trade_id == tid for d in arb.call("disputes", "GetDisputes", pb.GetDisputesRequest()).disputes),
            "arbitrator sees dispute", timeout=600, every=6)
    w = getattr(pb_winner(), winner)
    arb.call("disputes", "ResolveDispute", pb.ResolveDisputeRequest(trade_id=tid, winner=w, reason=pb_reason().OTHER,
                                                                   summary_notes=f"phase4 test ruling for {winner}"), timeout=900, retries=1)
    hv.log(case, "arbitrator resolved dispute", True, winner)
    t = flow.until(alice, tid, "is_payout_published", "dispute payout published", timeout=1200)
    t = alice.trade(tid)
    s = flow.summary(t)
    expect_buyer_more = winner == "BUYER"
    hv.log(case, "payout follows ruling", (s["buyer_payout"] > s["seller_payout"]) == expect_buyer_more, s)
    for k in ("alice", "bob", "arbitrator"):
        st = hv.safety_state(k, tid) or {}
        # Records with the same allocation pay the same amounts (only one can confirm), so the rule is
        # one live allocation per escrow, not one record. (Run 1 counted records: a test bug, kept as FAIL.)
        live = {p.get("allocation") for p in st.get("payouts", []) if p.get("status") in ("LIVE", "SETTLED_ON_CHAIN")}
        hv.log(case, f"{k}: at most one live allocation per escrow", len(live) <= 1,
               [{x: p.get(x) for x in ("kind", "role", "status", "allocation")} for p in st.get("payouts", [])])
    flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
    hv.log(case, "dispute trade completes", True, flow.summary(alice.trade(tid)))
    return tid


def pb_winner():
    return hv.pb_pb2.DisputeResult.Winner


def pb_reason():
    return hv.pb_pb2.DisputeResult.Reason


if __name__ == "__main__":
    print(main(*sys.argv[1:]))
