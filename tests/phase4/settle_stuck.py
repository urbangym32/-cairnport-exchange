"""Settle a trade that an earlier run left stuck (the buyer has sent payment but the seller can no longer
complete it, e.g. after a data-directory restore), through the dispute path: the buyer opens a dispute and
the arbitrator rules for the buyer. Checks that the dispute payout is the only payout for the escrow and
that each party's guard holds at most one live allocation. usage: settle_stuck.py <trade id> <case>"""
import sys

import flow
import hv
import s2_dispute

pb = hv.pb


def main(tid, case):
    n = flow.nodes()
    alice, bob, arb = n["alice"], n["bob"], n["arbitrator"]
    before = flow.summary(alice.trade(tid))
    hv.log(case, f"stuck trade {tid[:12]} before the dispute", None, before)
    if before["is_payout_published"]:   # e.g. completed on its own after a restart of the stack
        flow.payout_check(case, alice.trade(tid))
        return None
    alice.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
    hv.wait(lambda: any(d.trade_id == tid for d in arb.call("disputes", "GetDisputes", pb.GetDisputesRequest()).disputes),
            "arbitrator sees dispute", timeout=600, every=6)
    arb.call("disputes", "ResolveDispute", pb.ResolveDisputeRequest(trade_id=tid, winner=s2_dispute.pb_winner().BUYER,
                                                                   reason=s2_dispute.pb_reason().OTHER,
                                                                   summary_notes="phase4: settle a stuck trade"), timeout=900, retries=1)
    t = flow.until(alice, tid, "is_payout_published", "dispute payout published", timeout=1500)
    s = flow.summary(alice.trade(tid))
    hv.log(case, "stuck trade settled by dispute; payout follows the ruling", s["buyer_payout"] > s["seller_payout"], s)
    for k in ("alice", "bob", "arbitrator"):
        st = hv.safety_state(k, tid) or {}
        live = {p.get("allocation") for p in st.get("payouts", []) if p.get("status") in ("LIVE", "SETTLED_ON_CHAIN")}
        hv.log(case, f"{k}: at most one live allocation per escrow", len(live) <= 1,
               [{x: p.get(x) for x in ("kind", "role", "status")} for p in st.get("payouts", [])])
    return t.payout_tx_id


if __name__ == "__main__":
    print(main(*sys.argv[1:]))
