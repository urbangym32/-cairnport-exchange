"""Finish pilot trade 38 (clean): the seller's ConfirmPaymentReceived was refused because the loopback test node had
briefly lost its only peer (node B dropped node A after failing to parse one block during sync; they reconnected within
a few minutes) and Haveno treats a node with no peers as offline. pilot.py now retries this step."""
import p5, pilot
hv, pb, flow = p5.hv, p5.pb, p5.flow
case = "p38-clean"
n = flow.nodes(); alice, bob = n["alice"], n["bob"]
tid = "08vt8tL-155c055e-a4fd-445b-bfc4-6ebbde978977-1130"
hv.log(case, "first try: seller confirm refused, test node had no peers for a few minutes (node B rejected one block "
       "from node A during sync: 'wrong miner tx in block fb877ea3…', then reconnected)", None, tid)
pilot.confirm_received(bob, tid)
t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
flow.payout_check(case, t)
pilot.fmt(case, "payout", t.payout_tx_id, bob, tid)
pilot.one_live_allocation(case, tid)
t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
hv.log(case, "trade done", True, flow.summary(t))
