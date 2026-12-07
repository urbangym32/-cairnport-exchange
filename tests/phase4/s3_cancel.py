"""Scenario 3: cancellations. (a) Seller posts then cancels an offer: reserved funds are released and
the offer disappears for the buyer. (b) Buyer tries to take a cancelled offer: refused."""
import flow
import hv

pb = hv.pb
CASE = "s3-cancel"


def main():
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    # Run 11 failed because offers left open by earlier aborted runs kept funds reserved (FAIL kept); the check
    # now compares with the reserved balance before this offer.
    base = int(bob.balances().reserved_offer_balance)
    offer = flow.post_offer(bob, 5)
    hv.wait(lambda: int(bob.balances().reserved_offer_balance) > base, "funds reserved for offer", timeout=300, every=5)
    reserved = int(bob.balances().reserved_offer_balance)
    hv.log(CASE, "offer reserves seller funds", reserved > base, {"before": base / hv.ATOMIC, "after": reserved / hv.ATOMIC})
    hv.wait(lambda: any(o.id == offer.id for o in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code="BTC")).offers),
            "offer visible", timeout=300, every=5)
    bob.call("offers", "CancelOffer", pb.CancelOfferRequest(id=offer.id))
    hv.log(CASE, "seller cancelled offer", True, offer.id)
    hv.wait(lambda: int(bob.balances().reserved_offer_balance) <= base, "reserved funds released", timeout=600, every=6, mine_each=1)
    hv.log(CASE, "reserved funds released after cancel", True, {"before_offer": base / hv.ATOMIC, "now": int(bob.balances().reserved_offer_balance) / hv.ATOMIC})
    hv.wait(lambda: not any(o.id == offer.id for o in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code="BTC")).offers),
            "offer removed for buyer", timeout=300, every=5)
    hv.log(CASE, "cancelled offer no longer listed to buyer", True)
    try:
        alice.call("trades", "TakeOffer", pb.TakeOfferRequest(offer_id=offer.id, payment_account_id=flow.accounts()["alice"]), timeout=300, retries=1)
        hv.log(CASE, "taking a cancelled offer is refused", False, "accepted")
    except hv.grpc.RpcError as e:
        hv.log(CASE, "taking a cancelled offer is refused", True, e.details()[:200])


if __name__ == "__main__":
    main()
