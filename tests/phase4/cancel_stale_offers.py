#!/usr/bin/env python3
"""Harness: cancel every open offer of alice and bob (offers left open by failed or interrupted test runs reserve the
traders' funds; with enough of them a later offer fails with "Not enough funds"). Isolated testnet only."""
import json

import hv
from hv import pb

out = {}
for who in ("bob", "alice"):
    n = hv.Node(who)
    done = []
    for d in ("SELL", "BUY"):
        for o in n.call("offers", "GetMyOffers", pb.GetMyOffersRequest(direction=d, currency_code="BTC"), timeout=120).offers:
            try:
                n.call("offers", "CancelOffer", pb.CancelOfferRequest(id=o.id), timeout=120)
                done.append(o.amount / hv.ATOMIC)
            except Exception as e:  # noqa: BLE001
                done.append(f"failed {o.id[:8]}: {str(e)[:80]}")
    out[who] = done
print(json.dumps({"cancelled": out}))
