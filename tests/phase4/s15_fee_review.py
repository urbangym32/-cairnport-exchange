"""Scenario 15 (Haveno 0023-0024): deposit and payout fee review.

Parts (argv[1]):
  quote     fee quote, approval required, limit refusal, then a normal trade with the full fee breakdown:
            trade amount, each security deposit, deposit tx size, fee rate and fee in VEY; escrow receives the agreed
            deposits (the deposit fee is paid on top); payout amounts are the agreed terms minus each party's fee share.
  load      sustained top-tier load: the quote rises, a trade within the default limits is stopped before any deposit
            is committed (offer stays available, balances unchanged); after the user raises limits and approves, three
            trades fund under load; then a cooperative payout, an arbitrated payout and a payout after a seller restart,
            all while the load continues; amounts exact; payouts confirm once the load stops.
  oneside   the arbitrator relays only the maker's deposit (test fault): the maker's funds sit alone in escrow;
            the maker opens a dispute and the arbitrator refunds the maker's escrowed amount; the taker's inputs are released.
  small     trades of 0.25, 0.5, 1 and 2 VEY without load: every fee measured; the minimum trade size is derived.
Secrets are never printed. Run ids end -fee0024.
"""
import decimal
import sys
import time

import chain
import flow
import hv
import vey

pb = hv.pb
CASE = "s15-fee-review"
VEY = hv.ATOMIC
RAISED = "-Dcairnport.maxDepositFee=1000000000000 -Dcairnport.maxDepositFeePct=20"  # 1 VEY, 20% (user raised limits)


def v(atomic):
    return round(int(atomic) / VEY, 12)


def winner(name):
    return getattr(hv.pb_pb2.DisputeResult.Winner, name)


def reason(name):
    return getattr(hv.pb_pb2.DisputeResult.Reason, name)


def tx_info(txid):
    """Size, fee and outputs of a transaction from node A (no secrets)."""
    r = vey.other(vey.NODE, "get_transactions", {"txs_hashes": [txid], "decode_as_json": True})
    t = (r.get("txs") or [{}])[0]
    if not t:
        return None
    import json
    j = json.loads(t["as_json"])
    size = len(t["as_hex"]) // 2 if t.get("as_hex") else None
    fee = j.get("rct_signatures", {}).get("txnFee")
    return {"size_bytes": size, "fee": fee, "inputs": len(j.get("vin", [])), "outputs": len(j.get("vout", [])),
            "in_pool": t.get("in_pool"), "height": t.get("block_height")}


def agreed_deposit(amount, pct):
    d = int((decimal.Decimal(int(amount)) * decimal.Decimal(str(pct))).to_integral_value(rounding=decimal.ROUND_HALF_UP))
    return max(d, VEY // 10)  # Haveno minimum security deposit 0.1


def breakdown(tag, alice, bob, tid, offer, quote):
    """Item 1/2: the fee breakdown in VEY, and whether escrow received the agreed deposits."""
    ta, tb = alice.trade(tid), bob.trade(tid)
    amount = int(ta.amount)
    bd_agreed = agreed_deposit(amount, offer.buyer_security_deposit_pct)
    sd_agreed = agreed_deposit(amount, offer.seller_security_deposit_pct)
    maker_tx, taker_tx = tx_info(ta.maker_deposit_tx_id), tx_info(ta.taker_deposit_tx_id)
    fees = {"buyer (taker, alice)": int(ta.buyer_deposit_tx_fee), "seller (maker, bob)": int(tb.seller_deposit_tx_fee)}
    rate = int(quote.get("rate_per_byte", 0))
    out = {
        "trade_amount_vey": v(amount),
        "buyer_security_deposit_agreed_vey": v(bd_agreed), "buyer_security_deposit_in_escrow_vey": v(ta.buyer_security_deposit),
        "seller_security_deposit_agreed_vey": v(sd_agreed), "seller_security_deposit_in_escrow_vey": v(ta.seller_security_deposit),
        "maker_fee_vey": v(ta.maker_fee), "taker_fee_vey": v(ta.taker_fee),
        "deposit_tier": quote.get("tier"), "tier_rate_atomic_per_byte": rate, "tier_rate_vey_per_kB": rate * 1000 / VEY,
        "seller_deposit_tx": maker_tx, "buyer_deposit_tx": taker_tx,
        "deposit_fee_vey": {k: v(x) for k, x in fees.items()},
        "deposit_fee_pct_of_own_security_deposit": {
            "buyer": round(100 * fees["buyer (taker, alice)"] / bd_agreed, 2), "seller": round(100 * fees["seller (maker, bob)"] / sd_agreed, 2)},
        "deposit_fee_pct_of_trade_amount": {k: round(100 * x / amount, 3) for k, x in fees.items()},
        "implied_weight_from_fee": {k: (x // rate if rate else None) for k, x in fees.items()},
    }
    hv.log(CASE, f"{tag}: fee breakdown", None, out)
    intact = int(ta.buyer_security_deposit) == bd_agreed and int(ta.seller_security_deposit) == sd_agreed
    hv.log(CASE, f"{tag}: escrow holds the agreed security deposits (deposit fees paid on top, not from escrow)", intact,
           {"buyer": [int(ta.buyer_security_deposit), bd_agreed], "seller": [int(ta.seller_security_deposit), sd_agreed]})
    return out


def balances(node):
    b = node.balances()
    return {"balance": int(b.balance), "available": int(b.available_balance), "reserved": int(b.reserved_offer_balance) + int(b.reserved_trade_balance)}


def offer_open(bob, offer_id):
    return any(o.id == offer_id for o in bob.call("offers", "GetMyOffers", pb.GetMyOffersRequest(direction="SELL", currency_code="BTC")).offers)


def expect_refused(tag, alice, bob, offer, approve, needle):
    before = balances(alice)
    try:
        t = flow.take_offer(alice, offer.id, approve=approve)
        hv.log(CASE, f"{tag}: take refused before any deposit is committed", False, {"trade": t.trade_id, "state": t.state})
        return t.trade_id
    except Exception as e:
        msg = getattr(e, "details", lambda: str(e))() or str(e)
        time.sleep(20)
        after = balances(alice)
        committed = [t for t in alice.call("trades", "GetTrades", pb.GetTradesRequest()).trades if t.trade_id == offer.id]
        hv.log(CASE, f"{tag}: take refused before any deposit is committed", needle in msg and not committed,
               {"error": msg[:400], "trade_exists": bool(committed)}, f"error contains '{needle}', no trade")
        hv.log(CASE, f"{tag}: buyer balance unchanged and nothing reserved after the refusal",
               after["balance"] == before["balance"] and after["reserved"] == before["reserved"], {"before": before, "after": after})
        hv.log(CASE, f"{tag}: offer still available to take (trade paused, not lost)", offer_open(bob, offer.id), None)
        return None


def complete(tag, alice, bob, tid, mine_each=1, unlock=True):
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid), timeout=900)
    flow.until(bob, tid, "is_payment_sent", f"{tag}: seller sees payment sent", timeout=1800, mine_each=0)
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=1500)
    t = flow.until(alice, tid, "is_payout_published", f"{tag}: payout published", timeout=2400, mine_each=0)
    hv.log(CASE, f"{tag}: payout published with no dispute", t.dispute_state == "NO_DISPUTE", flow.summary(t))
    flow.payout_check(CASE + f" {tag}", t)
    if unlock:
        t = flow.until(alice, tid, "is_payout_unlocked", f"{tag}: payout unlocked", timeout=2400, mine_each=mine_each)
    return t


def part_quote():
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    amount = 6.91
    q = flow.quote(alice, amount)
    hv.log(CASE, "quote: deposit fee quote without load", q["tier"] in (1, 2) and int(q["estimated_fee"]) < int(q["configured_limit"]), q)
    offer = flow.post_offer(bob, amount)
    expect_refused("no approval", alice, bob, offer, 0, "needs the user's approval")
    expect_refused("approval below the fee", alice, bob, offer, 1, "exceeds the limit")
    tid = flow.take_offer(alice, offer.id).trade_id
    hv.log(CASE, "quote: approved trade taken", True, {"trade": tid, "approved_up_to": flow.default_approval(alice, amount)})
    flow.until(alice, tid, "is_deposits_unlocked", "quote: deposits unlocked", timeout=1800)
    breakdown("no load", alice, bob, tid, offer, q)
    complete("no load", alice, bob, tid)


def part_load():
    n = flow.nodes()
    alice, bob, arb = n["alice"], n["bob"], n["arbitrator"]
    chain.Traffic.prime()
    traffic = chain.Traffic(block_secs=60, min_backlog=450)
    traffic.start()
    try:
        hv.wait(lambda: flow.quote(alice, 7.21)["tier"] >= 3, "quote rises under load", timeout=1800, every=20, mine_each=0)
        q = flow.quote(alice, 7.21)
        hv.log(CASE, "load: quote under load", None, q)
        offer = flow.post_offer(bob, 7.21)
        expect_refused("load, default limits", alice, bob, offer, "limit", "exceeds the limit")
        # the user raises the limits on both trading nodes and approves the quoted fee with 50% headroom
        for k in ("alice", "bob"):
            hv.node_cmd("stop", k)
        time.sleep(15)
        for k in ("alice", "bob"):
            hv.node_cmd("start", k, RAISED)
        for k in ("alice", "bob"):
            hv.Node(k).ready(timeout=900)
        hv.log(CASE, "load: user raised the deposit fee limits and restarted", True, RAISED)
        trades = {}
        for tag, amt in (("cooperative", 7.23), ("arbitrated", 7.27), ("restart", 7.29)):
            # each user approves its own dry-run quote with 25% headroom (fee0024: one shared 2200-weight estimate was
            # below the maker's real 7562-weight deposit, so the maker's deposit was refused; FAIL kept)
            qb, qa = flow.quote(bob, amt), flow.quote(alice, amt)
            ab, aa = int(int(qb["estimated_fee"]) * 1.25), int(int(qa["estimated_fee"]) * 1.25)
            o = flow.post_offer(bob, amt, approve=ab)
            t = flow.take_offer(alice, o.id, approve=aa)
            trades[tag] = (t.trade_id, o, qa)
            hv.log(CASE, f"load {tag}: taken with approval", True, {"trade": t.trade_id, "approved": {"seller": ab, "buyer": aa},
                                                                   "quote_seller": qb, "quote_buyer": qa})
        for tag, (tid, o, qq) in trades.items():
            flow.until(alice, tid, "is_deposits_unlocked", f"load {tag}: deposits unlocked under load", timeout=5400, mine_each=0)
            hv.log(CASE, f"load {tag}: deposits unlocked under load", True, {"blocks": len(traffic.all_blocks())})
            breakdown(f"load {tag}", alice, bob, tid, o, qq)
        # cooperative payout while load continues
        tid = trades["cooperative"][0]
        complete("load cooperative", alice, bob, tid, unlock=False)
        # arbitrated payout while load continues
        tid = trades["arbitrated"][0]
        alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid), timeout=900)
        flow.until(bob, tid, "is_payment_sent", "load arbitrated: seller sees payment sent", timeout=1800, mine_each=0)
        bob.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
        hv.wait(lambda: any(d.trade_id == tid for d in arb.call("disputes", "GetDisputes", pb.GetDisputesRequest()).disputes),
                "arbitrator sees dispute", timeout=900, every=6, mine_each=0)
        arb.call("disputes", "ResolveDispute", pb.ResolveDisputeRequest(trade_id=tid, winner=winner("BUYER"), reason=reason("OTHER"),
                                                                       summary_notes="s15 arbitrated payout under load"), timeout=900, retries=1)
        t = flow.until(alice, tid, "is_payout_published", "load arbitrated: dispute payout published", timeout=2400, mine_each=0)
        hv.log(CASE, "load arbitrated: dispute payout published under load", True, flow.summary(t))
        flow.payout_check(CASE + " load arbitrated", t)
        # restart the seller before it confirms payment, under load
        tid = trades["restart"][0]
        alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid), timeout=900)
        flow.until(bob, tid, "is_payment_sent", "load restart: seller sees payment sent", timeout=1800, mine_each=0)
        hv.node_cmd("kill", "bob")
        time.sleep(10)
        hv.node_cmd("start", "bob", RAISED)
        bob = hv.Node("bob")
        bob.ready(timeout=900)
        hv.log(CASE, "load restart: seller killed and restarted under load", True)
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=1500)
        t = flow.until(alice, tid, "is_payout_published", "load restart: payout published after restart", timeout=2400, mine_each=0)
        hv.log(CASE, "load restart: payout published after the restart, no dispute", t.dispute_state == "NO_DISPUTE", flow.summary(t))
        flow.payout_check(CASE + " load restart", t)
        # are payouts (default fee) confirmed while the load continues? observe for 15 minutes
        t0 = time.time()
        while time.time() - t0 < 900:
            time.sleep(30)
        during = {tag: bool(alice.trade(tid).is_payout_confirmed) for tag, (tid, _, _) in trades.items()}
        payout_fees = {tag: v(int(alice.trade(tid).buyer_payout_tx_fee) + int(alice.trade(tid).seller_payout_tx_fee)) for tag, (tid, _, _) in trades.items()}
        hv.log(CASE, "load: payouts confirmed while the top-tier load continued (15 min observed)", None,
               {"confirmed": during, "payout_fee_vey": payout_fees, "generator_restarts": getattr(traffic, "restarts", 0)},
               note="payouts pay the default fee (cap 0.05 VEY), so top-tier traffic is mined first")
    finally:
        traffic.stop()
        blocks = traffic.all_blocks()
        full = [b for b in blocks if b["weight"] >= 0.8 * max(x["weight"] for x in blocks)] if blocks else []
        hv.log(CASE, "load: blocks loaded during the run", None, {"blocks": len(blocks), "loaded": len(full), "sent": traffic.sent,
                                                                  "errors": traffic.errors, "generator_restarts": getattr(traffic, "restarts", 0)})
    vey.settle(hv.miner_address(), confirmations=0, timeout=1800)
    for tag, (tid, _, _) in trades.items():
        t = flow.until(alice, tid, "is_payout_unlocked", f"load {tag}: payout unlocked after load", timeout=2400)
        hv.log(CASE, f"load {tag}: payout unlocked once the load stopped", True, flow.summary(t))
    for k in ("alice", "bob"):
        hv.node_cmd("stop", k)
    time.sleep(15)
    for k in ("alice", "bob"):
        hv.node_cmd("start", k)
        hv.Node(k).ready(timeout=900)


def part_oneside():
    n = flow.nodes()
    alice, bob, arb = n["alice"], n["bob"], n["arbitrator"]
    # fee0024 run: the taker re-published its own deposit (Haveno does this for redundancy), so the fault did not
    # hold (FAIL kept); the flag now also stops the taker's re-publish, so it is set on the arbitrator and the taker
    for k in ("arbitrator", "alice"):
        hv.node_cmd("stop", k)
    time.sleep(15)
    for k in ("arbitrator", "alice"):
        hv.node_cmd("start", k, "-Dcairnport.test.relayOnlyMakerDeposit=true")
        hv.Node(k).ready(timeout=900)
    arb, alice = hv.Node("arbitrator"), hv.Node("alice")
    try:
        alice_before = balances(alice)
        o = flow.post_offer(bob, 6.99)  # 6.93 (fee0024) and 6.97 (fee0026) left open
        tid = flow.take_offer(alice, o.id).trade_id
        hv.log(CASE, "oneside: trade taken; arbitrator relays only the maker (seller) deposit", True, {"trade": tid})
        t = alice.trade(tid)
        hv.wait(lambda: (tx_info(alice.trade(tid).maker_deposit_tx_id) or {}).get("height"), "maker deposit mined", timeout=1200, every=10, mine_each=1)
        hv.mine(12)
        mk, tk = tx_info(alice.trade(tid).maker_deposit_tx_id), tx_info(alice.trade(tid).taker_deposit_tx_id)
        hv.log(CASE, "oneside: only the maker deposit is on chain", bool(mk and mk.get("height")) and not tk, {"maker": mk, "taker": tk})
        hv.wait(lambda: bob.trade(tid).state, "seller trade state", timeout=60, every=5, mine_each=0)
        # the seller funded the escrow alone, so it asks for its money back; its wallet must first see its own deposit
        # unlocked (fee0026: tried once right away and Haveno refused; the buyer then opened it; FAIL kept)
        opened, last = None, None
        t0 = time.time()
        while time.time() - t0 < 900 and not opened:
            try:
                bob.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
                opened = "seller (committed)"
            except Exception as e:
                last = (getattr(e, "details", lambda: str(e))() or str(e))[:300]
                hv.mine(1)
                time.sleep(20)
        if not opened:
            hv.log(CASE, "oneside: seller (committed) opens a dispute within 15 minutes", False, last)
            try:
                alice.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
                opened = "buyer"
            except Exception as e:
                hv.log(CASE, "oneside: buyer opens a dispute", False, (getattr(e, "details", lambda: str(e))() or str(e))[:300])
        hv.log(CASE, "oneside: dispute opened for the one-sided escrow", opened is not None, opened)
        if not opened:
            return
        hv.wait(lambda: any(d.trade_id == tid for d in arb.call("disputes", "GetDisputes", pb.GetDisputesRequest()).disputes),
                "arbitrator sees dispute", timeout=900, every=6)
        # refund: everything in escrow goes back to the seller (maker), who alone funded it
        arb.call("disputes", "ResolveDispute", pb.ResolveDisputeRequest(trade_id=tid, winner=winner("SELLER"), reason=reason("OTHER"),
                                                                       summary_notes="s15 refund of the only committed deposit"), timeout=900, retries=1)
        t = flow.until(bob, tid, "is_payout_published", "oneside: refund payout published", timeout=2400)
        tb = bob.trade(tid)
        escrow = int(tb.amount) + agreed_deposit(int(tb.amount), o.seller_security_deposit_pct)
        fee = int(tb.buyer_payout_tx_fee) + int(tb.seller_payout_tx_fee)
        hv.log(CASE, "oneside: seller refunded its escrowed amount minus the payout fee; buyer receives nothing",
               int(tb.seller_payout_amount) == escrow - fee and int(tb.buyer_payout_amount) == 0,
               {"seller_payout": int(tb.seller_payout_amount), "buyer_payout": int(tb.buyer_payout_amount), "escrow": escrow, "payout_fee": fee})
        flow.until(bob, tid, "is_payout_unlocked", "oneside: refund unlocked", timeout=2400)
        time.sleep(30)
        alice_after = balances(alice)
        hv.log(CASE, "oneside: buyer's uncommitted deposit inputs are released (balance and reservations as before, less nothing)",
               alice_after["balance"] == alice_before["balance"] and alice_after["reserved"] == alice_before["reserved"],
               {"before": alice_before, "after": alice_after, "buyer_trade_state": alice.trade(tid).state})
    finally:
        for k in ("arbitrator", "alice"):
            hv.node_cmd("stop", k)
        time.sleep(15)
        for k in ("arbitrator", "alice"):
            hv.node_cmd("start", k)
            hv.Node(k).ready(timeout=900)


def part_small():
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    rows = []
    for amt in (0.1, 0.26, 0.51, 1.01, 2.01, 5.01):  # fee0024 used 0.25-2.0 (tier bug, FAIL kept)
        q = flow.quote(alice, amt)
        o = flow.post_offer(bob, amt)
        try:
            tid = flow.take_offer(alice, o.id).trade_id
        except Exception as e:
            hv.log(CASE, f"small {amt}: trade taken", False, (getattr(e, "details", lambda: str(e))() or str(e))[:300])
            continue
        flow.until(alice, tid, "is_deposits_unlocked", f"small {amt}: deposits unlocked", timeout=1800)
        b = breakdown(f"small {amt}", alice, bob, tid, o, q)
        t = complete(f"small {amt}", alice, bob, tid)
        ta = alice.trade(tid)
        cost = {"maker_fee": int(ta.maker_fee), "taker_fee": int(ta.taker_fee), "buyer_deposit_fee": int(ta.buyer_deposit_tx_fee),
                "seller_deposit_fee": int(bob.trade(tid).seller_deposit_tx_fee),
                "payout_fee": int(ta.buyer_payout_tx_fee) + int(ta.seller_payout_tx_fee)}
        miner = cost["buyer_deposit_fee"] + cost["seller_deposit_fee"] + cost["payout_fee"]
        row = {"amount_vey": amt, **{k: v(x) for k, x in cost.items()}, "miner_fees_vey": v(miner),
               "miner_fees_pct": round(100 * miner / (amt * VEY), 3),
               "all_fees_pct": round(100 * (miner + cost["maker_fee"] + cost["taker_fee"]) / (amt * VEY), 3),
               "security_deposits_vey": [b["buyer_security_deposit_agreed_vey"], b["seller_security_deposit_agreed_vey"]]}
        rows.append(row)
        hv.log(CASE, f"small {amt}: measured costs", None, row)
    hv.log(CASE, "small: cost table", None, rows)


if __name__ == "__main__":
    part = sys.argv[1]
    {"quote": part_quote, "load": part_load, "oneside": part_oneside, "small": part_small}[part]()
