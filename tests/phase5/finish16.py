"""Finish pilot trade 16 (timeout case) after Haveno 0041: the seller's poll failed on a remaining multisig import need
after the FCMP++ dispute payout, so the seller never saw the payout. Checks as in pilot.py."""
import p5, pilot
hv, flow = p5.hv, p5.flow
case, tid = "p16-timeout", "ujwuuf-1ab79c57-a0e6-4af2-a710-9f2274a2af0b-1130"
for k in ("arbitrator", "alice", "bob"):
    pilot.ready_fresh(k)
hv.log(case, "first run: seller did not see the payout after restart (import-needed error blocked polling); fixed in Haveno 0041", False)
bob = hv.Node("bob")
flow.until(bob, tid, "is_payout_published", "seller sees the payout after restart", timeout=900)
hv.log(case, "seller back online and sees the payout (final build)", True)
t = hv.Node("alice").trade(tid)
pilot.fmt(case, "payout", t.payout_tx_id, hv.Node("alice"), tid)
pilot.one_live_allocation(case, tid)
t = flow.until(hv.Node("alice"), tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
hv.log(case, "trade done (final build)", True, flow.summary(t))
