"""Finish pilot trade 6 (QXSTFK), interrupted when the first build of veylorah-fcmp 0008 refused honest complete sets
(hash of a parsed tx computed without its rct message). Seller re-confirms if needed; checks as in pilot.py."""
import p5, pilot
hv, pb, flow = p5.hv, p5.pb, p5.flow
case, tid = "p06-clean", "QXSTFK-2d9412eb-b60f-425c-81af-6e8ee63a9cc3-1130"
for k in ("arbitrator", "alice", "bob"):
    hv.Node(k).ready(timeout=1800)
n = flow.nodes(); bob = n["bob"]
hv.log(case, "first 0008 build refused the honest complete payout (parsed-tx hash bug); fixed build restarted", False,
       "final transaction is not the one the proposal describes")
if not bob.trade(tid).is_payment_received:
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=1500)
flow.payout_check(case, t)
pilot.fmt(case, "payout", t.payout_tx_id)
pilot.one_live_allocation(case, tid)
t = flow.until(n["alice"], tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
hv.log(case, "trade done (fixed build)", True, flow.summary(t))
