"""Finish a trade left mid-flight by an aborted scenario run (buyer confirms payment sent, seller confirms
received), so it does not block later trades with the same payment amount. Logs the outcome."""
import sys

import flow
import hv

pb = hv.pb


def main(tid, case="leftover"):
    n = flow.nodes()
    a, b = n["alice"], n["bob"]
    t = a.trade(tid)
    if not t.is_payment_sent:
        flow.until(a, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
        a.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(b, tid, "is_payment_sent", "seller sees payment", timeout=900, mine_each=0)
    if not b.trade(tid).is_payment_received:
        b.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
    t = flow.until(a, tid, "is_payout_published", "payout", timeout=1500)
    flow.payout_check(case, t)
    hv.log(case, f"leftover trade {tid[:12]} completed", True, flow.summary(t))


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except TimeoutError as e:   # logged, so an aborted finish is a FAIL row, not only a traceback
        hv.log(sys.argv[2] if len(sys.argv) > 2 else "leftover", f"leftover trade {sys.argv[1][:12]} completed", False, str(e)[:300])
        sys.exit(1)
