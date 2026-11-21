#!/usr/bin/env python3
"""Settle trades that stopped runs left open (isolated testnet), and record each outcome.
- One-sided escrow (only the taker's deposit on chain, e.g. a test hook left set by a stopped run): the buyer, whose
  deposit is committed, opens a dispute and the arbitrator refunds it (the s15 oneside path). Checks that the buyer
  gets its whole deposit back minus the payout fee and the seller nothing from escrow.
- Both deposits present: mine until unlocked, then finish normally (finish_trade.py).
usage: settle_leftovers.py RUN_CASE TRADE_ID [TRADE_ID ...]"""
import sys
import time

import finish_trade
import flow
import hv
import s15_fee_review as s15
import vey

pb = hv.pb


def present(txid):
    r = vey.other(vey.NODE, "get_transactions", {"txs_hashes": [txid]})
    return bool(r.get("txs"))


def oneside(case, n, tid):
    alice, arb = n["alice"], n["arbitrator"]
    opened, last, t0 = False, None, time.time()
    while time.time() - t0 < 900 and not opened:
        try:
            alice.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
            opened = True
        except Exception as e:
            last = (getattr(e, "details", lambda: str(e))() or str(e))[:300]
            hv.mine(1)
            time.sleep(20)
    hv.log(case, f"leftover {tid[:8]}: the buyer (deposit committed) opens a dispute", opened, last)
    if not opened:
        return
    hv.wait(lambda: any(d.trade_id == tid for d in arb.call("disputes", "GetDisputes", pb.GetDisputesRequest()).disputes),
            "arbitrator sees dispute", timeout=900, every=6)
    arb.call("disputes", "ResolveDispute", pb.ResolveDisputeRequest(trade_id=tid, winner=s15.winner("BUYER"), reason=s15.reason("OTHER"),
                                                                   summary_notes="phase4 closure: refund of the only committed deposit of a leftover trade"),
             timeout=900, retries=1)
    flow.until(alice, tid, "is_payout_published", f"leftover {tid[:8]}: refund payout published", timeout=2400)
    t = alice.trade(tid)
    fee = int(t.buyer_payout_tx_fee) + int(t.seller_payout_tx_fee)
    deposit = s15.agreed_deposit(int(t.amount), t.offer.buyer_security_deposit_pct)
    got, other = int(t.buyer_payout_amount), int(t.seller_payout_amount)
    hv.log(case, f"leftover {tid[:8]}: buyer gets its whole deposit back minus the payout fee; seller nothing from escrow",
           got == deposit - fee and other == 0, {"deposit": deposit, "fee": fee, "buyer_payout": got, "seller_payout": other})


def main(case, tids):
    n = flow.nodes()
    for tid in tids:
        t = n["bob"].trade(tid)
        before = flow.summary(t)
        maker, taker = present(t.maker_deposit_tx_id), present(t.taker_deposit_tx_id)
        hv.log(case, f"leftover {tid[:8]} before settling", None, before | {"maker_deposit_present": maker, "taker_deposit_present": taker})
        if before["is_payout_published"]:
            continue
        if taker and not maker:
            oneside(case, n, tid)
        elif maker and taker:
            flow.until(n["alice"], tid, "is_deposits_unlocked", f"leftover {tid[:8]}: deposits unlocked", timeout=1800)
            finish_trade.main(tid, case)
        else:
            hv.log(case, f"leftover {tid[:8]}: no case for this deposit state", False, {"maker": maker, "taker": taker})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
