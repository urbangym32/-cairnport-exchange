# Product decisions

## D1. Operator-controlled fixed-price market (decided by Dave, 16 Nov 2026)

**Status:** decided, not built. It is scheduled for the pricing phase (Phase 7),
after the Haveno integration is proven. Nothing in this repository implements
it yet.

Cairnport will run a controlled market. The operator sets the VEY price, and
it applies only to trades inside Cairnport, not to VEY trades anywhere else.
Example at $10 per VEY:

1. The platform publishes the price.
2. Miners decide whether to sell at that price.
3. Buyers decide whether to buy at that price.
4. A trade completes only when a buyer and a seller both accept it.

Requirements, in Dave's words:

> Implement an operator-controlled fixed-price market. Only authorised
> administrators can update the price. Sellers choose quantities, not prices.
> Buyers see the total and fees before accepting. Record price changes, expire
> outdated offers and preserve the agreed price for accepted trades. Do not
> promise guaranteed purchases or redemption.

This needs custom changes to Haveno, whose offers today carry a seller-chosen
fixed or market-relative price. The work will cover:
- an operator price feed with admin authorisation;
- offers that hold a quantity only;
- an audit log of price changes;
- offers that expire when the price changes;
- a trade contract that locks in the price agreed when the trade was accepted.

The payout check (`tests/escrow.py`, R4) already verifies against the terms each
party agreed to, so the locked-in price will feed into those terms.
