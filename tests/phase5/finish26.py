"""Finish pilot trade 26 (clean): the buyer's 'payment sent' came before the seller's payment details arrived (test
timing; pilot.py now waits for them)."""
import time
import p5, pilot
hv, pb, flow = p5.hv, p5.pb, p5.flow
case = "p26-clean"
n = flow.nodes(); alice, bob = n["alice"], n["bob"]
tid = next(t.trade_id for t in alice.call("trades", "GetTrades", pb.GetTradesRequest()).trades if t.trade_id.startswith("dechdne"))
hv.log(case, "first try: payment sent before the seller's payment details arrived (test timing, pilot.py now waits)", None, tid)
pilot.confirm_sent(alice, tid)
flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=600, mine_each=0)
bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
flow.payout_check(case, t)
pilot.fmt(case, "payout", t.payout_tx_id, bob, tid)
pilot.one_live_allocation(case, tid)
t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
hv.log(case, "trade done", True, flow.summary(t))
