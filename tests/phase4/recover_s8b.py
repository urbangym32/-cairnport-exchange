#!/usr/bin/env python3
"""Operator recovery of the 0033 s8b trade fnYvAOkm (Phase 4 closure, O1). Isolated testnet only.

0033 stopped this trade in RECOVERY REQUIRED on bob (the acknowledgement-lag bug fixed in 0034); 0034 does not heal a
trade that already stopped. The documented operator procedure is used: prove the escrow unspent on chain, leave a
reason in bob's cairnport/recover/<trade id>, let the guard apply it (it merges the witness's records, adopts the
witness seq and still needs a fresh multisig export before any signature), then finish the trade normally (the seller
confirms payment received). Expect: recovery applied, exactly one payout, to the agreed amounts.
"""
import json

import hv
import flow

CASE = "o1-recover-s8b-fnYvAOkm"
TID = "fnYvAOkm-4d6f7f03-7d18-484c-ba61-17cf8fa767a2-1130"
ANCHOR = f"/home/vey/haveno/.cairnport-anchor/bob/{TID}.json"
REC = "/home/vey/haveno/bob/cairnport/recover"


def anchor():
    return json.loads(hv.hexec(f"cat {ANCHOR}"))


def main():
    a0 = anchor()
    alice, bob = hv.Node("alice"), hv.Node("bob")
    t_a, t_b = alice.trade(TID), bob.trade(TID)
    hv.log(CASE, "before: bob's guard in RECOVERY REQUIRED (0033 ack lag); no payout published; one payout record (CREATED, LIVE)",
           a0["recoveryRequired"] and not t_a.is_payout_published and not t_b.is_payout_published and len(a0["payouts"]) == 1,
           {"reason": a0["recoveryReason"], "seq": a0["seq"], "acked": a0["witnessAcked"], "alice_state": t_a.state, "bob_state": t_b.state})
    # the escrow is unspent on chain: both deposits mined, the escrow wallet's outputs unspent (the guard checks this
    # itself before applying the request; this is the operator's own look)
    deps = [t_b.maker_deposit_tx_id, t_b.taker_deposit_tx_id]
    hv.log(CASE, "operator check: both deposits mined, payout not published, so the escrow is unspent", all(deps) and not t_b.payout_tx_id,
           {"deposits": deps, "payout_tx": t_b.payout_tx_id or None})
    hv.hexec(f"mkdir -p {REC} && printf '%s' 'Phase 4 closure O1: 0033 acknowledgement-lag stop (fixed in 0034); escrow checked unspent by the operator' > {REC}/{TID}")
    # the guard applies a pending request on the user's next settlement action: bob (the seller in this trade) confirms
    # payment received. After recovery the wallet must export fresh multisig info before it signs ("stale data"), which
    # Haveno handles by re-exporting; the confirmation is repeated until the payout is out (at most 4 times)
    errs = []
    for attempt in range(4):
        try:
            bob.call("trades", "ConfirmPaymentReceived", hv.pb.ConfirmPaymentReceivedRequest(trade_id=TID), timeout=900)
            errs.append("ok")
        except hv.grpc.RpcError as e:
            errs.append(e.details()[:300])
        try:
            hv.wait(lambda: alice.trade(TID).is_payout_published or bob.trade(TID).is_payout_published, "payout published", timeout=600, every=10, mine_each=1)
            break
        except TimeoutError:
            continue
    a1 = anchor()
    ev = [e for e in a1["events"] if "operator recovery" in e or "merged during recovery" in e]
    hv.log(CASE, "bob's guard applied the operator recovery (escrow verified unspent, witness records merged, witness seq adopted)",
           not a1["recoveryRequired"] and any("operator recovery recorded" in e for e in ev),
           {"events": [e[:220] for e in ev[-3:]], "seq": a1["seq"], "acked": a1["witnessAcked"], "confirm_attempts": errs})
    hv.wait(lambda: alice.trade(TID).is_payout_published and bob.trade(TID).is_payout_published, "both see the payout", timeout=1800, every=10, mine_each=1)
    t = alice.trade(TID)
    flow.payout_check(CASE, t)
    a2 = anchor()
    hv.log(CASE, "after: the payout is published; bob's guard has no recovery required",
           not a2["recoveryRequired"] and bool(t.payout_tx_id), {"payout_tx": t.payout_tx_id, "records": [(p["role"], p["status"]) for p in a2["payouts"]],
                                                                   "pin_set": bool(a2.get("witnessPin"))})



def settled():
    """Second part: once the payout confirms, the guard resolves its records (escrow spent on chain)."""
    t = hv.Node("alice").trade(TID)
    hv.wait(lambda: all(p["status"] == "SETTLED_ON_CHAIN" for p in anchor()["payouts"]), "records settled", timeout=1800, every=15, mine_each=1)
    a = anchor()
    hv.log(CASE, "after confirmation: every payout record of bob's guard is SETTLED_ON_CHAIN by the published payout",
           all(p["status"] == "SETTLED_ON_CHAIN" for p in a["payouts"]) and not a["recoveryRequired"],
           {"payout_tx": t.payout_tx_id, "records": [(p["role"], p["status"], (p.get("note") or "")[:90]) for p in a["payouts"]]})


if __name__ == "__main__":
    import sys
    settled() if sys.argv[1:] == ["settled"] else main()
