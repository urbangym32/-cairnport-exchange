"""Shared trade-flow steps for the Phase 4 scenarios. Bob (seller) makes a SELL offer for BTC at a
# Distinct trade amounts per scenario: Haveno refuses a maker trade whose payment amount matches another open trade on the same account ("temporarily unavailable").
fixed price (no public price feed is reachable from the isolated network); Alice (buyer) takes it.
The arbitrator is the registered dev-key arbitrator."""
import json
import os

import hv

pb = hv.pb
PRICE = "0.005"  # fixed BTC per VEY for the test offers


def nodes():
    return {n: hv.Node(n) for n in ("arbitrator", "alice", "bob")}


def accounts():
    return json.load(open(os.path.join(hv.HERE, ".setup.json")))["accounts"]


def post_offer(bob, amount_vey, deposit_pct=0.15):
    acct = accounts()["bob"]
    for attempt in range(5):
        try:
            return _post(bob, acct, amount_vey, deposit_pct)
        except hv.grpc.RpcError as e:
            if "No connection to Monero node" not in (e.details() or "") or attempt == 4:
                raise
            hv.log("infra", "offer post retried: Haveno briefly lost its monerod connection", None, e.details()[:160])
            hv.time.sleep(20)


def _post(bob, acct, amount_vey, deposit_pct):
    offer = bob.call("offers", "PostOffer", pb.PostOfferRequest(
        currency_code="BTC", direction="SELL", price=PRICE, use_market_based_price=False,
        amount=int(amount_vey * hv.ATOMIC), min_amount=int(amount_vey * hv.ATOMIC),
        security_deposit_pct=deposit_pct, payment_account_id=acct), timeout=600).offer
    return offer


def take_offer(alice, offer_id):
    acct = accounts()["alice"]
    hv.wait(lambda: any(o.id == offer_id for o in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code="BTC")).offers),
            "offer visible to buyer", timeout=300, every=5)
    for attempt in range(6):
        try:
            r = alice.call("trades", "TakeOffer", pb.TakeOfferRequest(offer_id=offer_id, payment_account_id=acct), timeout=900, retries=1)
            break
        except hv.grpc.RpcError as e:
            if "temporarily unavailable" not in (e.details() or "") or attempt == 5:
                raise
            hv.log("infra", "take offer retried: maker reported offer temporarily unavailable", None, e.details()[:160])
            hv.time.sleep(30)
    if r.HasField("failure_reason") and r.failure_reason.description:
        raise RuntimeError(f"take failed: {r.failure_reason.description}")
    return r.trade


def until(node, trade_id, attr, what, timeout=1800, mine_each=1):
    hv.wait(lambda: getattr(node.trade(trade_id), attr), what, timeout=timeout, every=6, mine_each=mine_each)
    return node.trade(trade_id)


def summary(t):
    return {k: getattr(t, k) for k in ("state", "phase", "payout_state", "dispute_state", "is_deposits_unlocked", "is_payout_published")} | {
        "amount": int(t.amount) / hv.ATOMIC, "buyer_payout": int(t.buyer_payout_amount) / hv.ATOMIC,
        "seller_payout": int(t.seller_payout_amount) / hv.ATOMIC}


def payout_check(case, t):
    """Recipient amounts must equal the contract terms minus only that party's share of the payout fee:
    buyer gets amount + buyer deposit - buyer fee share; seller gets seller deposit - seller fee share."""
    amount, bd, sd = int(t.amount), int(t.buyer_security_deposit), int(t.seller_security_deposit)
    bf, sf = int(t.buyer_payout_tx_fee), int(t.seller_payout_tx_fee)
    bp, sp = int(t.buyer_payout_amount), int(t.seller_payout_amount)
    ok = bp == amount + bd - bf and sp == sd - sf
    hv.log(case, "payout recipient amounts = agreed terms minus own share of fee", ok,
           {"buyer_payout": bp, "seller_payout": sp, "buyer_fee": bf, "seller_fee": sf},
           {"buyer_payout": amount + bd - bf, "seller_payout": sd - sf})
    return ok
