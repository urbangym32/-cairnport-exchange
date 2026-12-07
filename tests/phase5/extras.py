"""Phase 5 extra cases on FCMP++ (after the 50-trade pilot): offer cancellation and funds reservation, delayed
confirmations, and restarts at the significant stages of a trade. Loopback FCMP++ QA testnet only.

  e1  offer post reserves funds; cancel releases them; a cancelled offer cannot be taken
  e2  delayed confirmations: no blocks for 4 minutes after the deposits are published; the buyer cannot mark payment
      sent before the deposits unlock; then blocks resume and the trade completes
  e3  restarts: seller restarted after deposits published, buyer restarted after payment sent, seller restarted after
      confirming receipt before the payout is seen; the trade still completes with one FCMP++ payout

Usage: python3 extras.py [e1 e2 e3]"""
import sys
import time

import p5
import pilot

hv, pb, flow = p5.hv, p5.pb, p5.flow
AMOUNTS = {"e1": 1.913, "e2": 3.137, "e3": 3.161}
# e2 first ran at 1.937 VEY: the 2% deposit-fee cap refused the take before any deposit was committed (the maker's
# deposit had a heavy input set). That is the cap working; the cases now use amounts where 2% covers the fee.


def reserved(node):
    b = node.balances()
    return int(b.reserved_offer_balance)


def e1():
    case = "p5x-e1-offer-cancel"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    before = reserved(bob)
    o = flow.post_offer(bob, AMOUNTS["e1"])
    hv.log(case, "posting the offer reserves the seller's funds", reserved(bob) > before, {"reserved_before": before, "reserved_after": reserved(bob)})
    hv.wait(lambda: any(x.id == o.id for x in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code="BTC")).offers),
            "offer visible to buyer", timeout=300, every=5)
    bob.call("offers", "CancelOffer", pb.CancelOfferRequest(id=o.id))
    hv.wait(lambda: reserved(bob) <= before, "reservation released", timeout=300, every=5)
    hv.log(case, "cancelling releases the reservation", reserved(bob) <= before, {"reserved": reserved(bob)})
    hv.wait(lambda: not any(x.id == o.id for x in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code="BTC")).offers),
            "offer gone from the buyer's book", timeout=300, every=5)
    try:
        alice.call("trades", "TakeOffer", pb.TakeOfferRequest(offer_id=o.id, payment_account_id=flow.accounts()["alice"],
                                                              approved_max_deposit_fee=10 ** 11), timeout=300, retries=1)
        took = True
    except hv.grpc.RpcError as e:
        took = False
        why = e.details()
    hv.log(case, "a cancelled offer cannot be taken", not took, None if took else why[:200])


def e2():
    case = "p5x-e2-delayed-confirmations"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    o = flow.post_offer(bob, AMOUNTS["e2"])
    tid = flow.take_offer(alice, o.id).trade_id
    t = flow.until(alice, tid, "is_deposits_published", "deposits published", timeout=900, mine_each=0)
    pilot.fmt(case, "maker deposit", t.maker_deposit_tx_id)
    pilot.fmt(case, "taker deposit", t.taker_deposit_tx_id)
    time.sleep(240)  # no blocks
    t = alice.trade(tid)
    hv.log(case, "after 4 minutes without blocks the deposits are not unlocked", not t.is_deposits_unlocked, flow.summary(t))
    try:
        alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
        early = True
    except hv.grpc.RpcError as e:
        early, why = False, e.details()
    hv.log(case, "the buyer cannot mark payment sent before the deposits unlock", not early, None if early else why[:200])
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked after blocks resume", timeout=1800)
    pilot.confirm_sent(alice, tid)
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=600, mine_each=0)
    pilot.confirm_received(bob, tid)
    t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
    flow.payout_check(case, t)
    pilot.fmt(case, "payout", t.payout_tx_id, bob, tid)
    t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
    hv.log(case, "trade done", True, flow.summary(t))


def e3():
    case = "p5x-e3-restarts"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    o = flow.post_offer(bob, AMOUNTS["e3"])
    tid = flow.take_offer(alice, o.id).trade_id
    flow.until(alice, tid, "is_deposits_published", "deposits published", timeout=900, mine_each=0)
    pilot.restart("bob")
    bob = hv.Node("bob")
    t = flow.until(bob, tid, "is_deposits_unlocked", "seller restarted after deposits published; deposits unlock", timeout=1800)
    hv.log(case, "seller restarted after the deposits were published and still sees the trade", True, flow.summary(t))
    pilot.confirm_sent(alice, tid)
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=600, mine_each=0)
    pilot.restart("alice")
    alice = hv.Node("alice")
    t = alice.trade(tid)
    hv.log(case, "buyer restarted after payment sent; the trade still shows payment sent", t.is_payment_sent, flow.summary(t))
    pilot.confirm_received(bob, tid)
    pilot.restart("bob")
    bob = hv.Node("bob")
    t = flow.until(bob, tid, "is_payout_published", "payout published after the seller's restart", timeout=1500)
    flow.payout_check(case, t)
    pilot.fmt(case, "payout", t.payout_tx_id, bob, tid)
    pilot.one_live_allocation(case, tid)
    t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
    hv.log(case, "trade done after three restarts", True, flow.summary(t))


if __name__ == "__main__":
    for name in sys.argv[1:] or ["e1", "e2", "e3"]:
        print("===", name, flush=True)
        globals()[name]()
