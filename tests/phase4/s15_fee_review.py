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
  oneside seller|buyer  (0028) only the seller's or only the buyer's deposit is relayed; the funding party is refunded
            and the other party's funds are released by themselves, without closing the trade or a restart.
  droprecord maker|taker (0028) a depositor's saved fee record is missing at relay: nothing is relayed.
  arbrestart (0028) the arbitrator restarts between the two deposit requests; the relay check is rebuilt from the txs.
  approval  (0028) approval revoke on refusal, unapproved retry (also after a restart), consumption, maker expiry, cancel.
Secrets are never printed.
"""
import decimal
import os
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



def confirm_payment_sent(alice, tid, tries=20):
    """ConfirmPaymentSent, retried while Haveno says the seller's payment account details have not arrived yet (a race in
    the test, seen in -final0033 approval c and payoutevict; the trades completed when retried later)."""
    for i in range(tries):
        try:
            return alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid), timeout=900)
        except hv.grpc.RpcError as e:
            if "payment account details have been received" not in (e.details() or "") or i == tries - 1:
                raise
            time.sleep(15)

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
    confirm_payment_sent(alice, tid)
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
    amount = float(os.environ.get("S15_QUOTE_AMOUNT", "6.91"))  # distinct per run: a refused take of the same amount is remembered as "offer taken"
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
        confirm_payment_sent(alice, tid)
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
        confirm_payment_sent(alice, tid)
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


FLAG_NODES = ("arbitrator", "alice", "bob")


def restart_nodes(names, opts=""):
    for k in names:
        hv.node_cmd("stop", k)
    # wait for each node to exit before starting it again; the arbitrator holds hundreds of trade wallets and a start
    # while the old process still runs never initialises ("arbitrator not initialised" in the 0033 full suite)
    for k in names:
        try:
            hv.wait(lambda: not hv.hexec(f"pgrep -f '[a]ppDataDir=/home/vey/haveno/{k} ' || true").strip(), f"{k} stopped", timeout=600, every=3)
        except TimeoutError:
            pass
        hv.node_cmd("kill", k)
    for k in names:
        hv.node_cmd("start", k, opts)
        hv.Node(k).ready(timeout=1800)
    return {k: hv.Node(k) for k in ("arbitrator", "alice", "bob")}


def part_oneside(committed="seller"):
    """One-sided escrow (Haveno 0027 refund, 0028 release). committed=seller: only the maker's (bob, seller) deposit is
    relayed; committed=buyer: only the taker's (alice, buyer). The party whose deposit never committed must get its
    funds back by itself, without closing the trade or restarting (review of 76f4c40, finding 1)."""
    keep = "maker" if committed == "seller" else "taker"
    tag = f"oneside {committed}-only"
    n = restart_nodes(FLAG_NODES, f"-Dcairnport.test.relayOnlyDeposit={keep}")
    arb, alice, bob = n["arbitrator"], n["alice"], n["bob"]
    winner_node, loser_node = (bob, alice) if committed == "seller" else (alice, bob)
    loser_name = "buyer (alice)" if committed == "seller" else "seller (bob)"
    try:
        loser_before = balances(loser_node)
        o = flow.post_offer(bob, float(os.environ.get("S15_ONESIDE_AMOUNT", 6.21 if committed == "seller" else 6.23)))  # distinct amounts (Haveno refuses same-amount trades); fee0029 used 6.61/6.63
        tid = flow.take_offer(alice, o.id).trade_id
        hv.log(CASE, f"{tag}: trade taken; arbitrator relays only the {keep} ({committed}) deposit", True, {"trade": tid})
        kept_attr = "maker_deposit_tx_id" if keep == "maker" else "taker_deposit_tx_id"
        drop_attr = "taker_deposit_tx_id" if keep == "maker" else "maker_deposit_tx_id"
        hv.wait(lambda: (tx_info(getattr(alice.trade(tid), kept_attr)) or {}).get("height"), f"{keep} deposit mined", timeout=1200, every=10, mine_each=1)
        hv.mine(12)
        kept, dropped = tx_info(getattr(alice.trade(tid), kept_attr)), tx_info(getattr(alice.trade(tid), drop_attr))
        hv.log(CASE, f"{tag}: only the {committed}'s deposit is on chain", bool(kept and kept.get("height")) and not dropped, {"kept": kept, "dropped": dropped})
        opened, last = None, None
        t0 = time.time()
        while time.time() - t0 < 900 and not opened:
            try:
                winner_node.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
                opened = committed
            except Exception as e:
                last = (getattr(e, "details", lambda: str(e))() or str(e))[:300]
                hv.mine(1)
                time.sleep(20)
        hv.log(CASE, f"{tag}: the {committed} (deposit committed) opens a dispute", opened is not None, opened or last)
        if not opened:
            return
        hv.wait(lambda: any(d.trade_id == tid for d in arb.call("disputes", "GetDisputes", pb.GetDisputesRequest()).disputes),
                "arbitrator sees dispute", timeout=900, every=6)
        arb.call("disputes", "ResolveDispute", pb.ResolveDisputeRequest(trade_id=tid, winner=winner(committed.upper()), reason=reason("OTHER"),
                                                                       summary_notes=f"s15 refund of the only committed deposit ({committed})"), timeout=900, retries=1)
        t = flow.until(winner_node, tid, "is_payout_published", f"{tag}: refund payout published", timeout=2400)
        tw = winner_node.trade(tid)
        amount = int(tw.amount)
        escrow = amount + agreed_deposit(amount, o.seller_security_deposit_pct) if committed == "seller" else agreed_deposit(amount, o.buyer_security_deposit_pct)
        fee = int(tw.buyer_payout_tx_fee) + int(tw.seller_payout_tx_fee)
        got = int(tw.seller_payout_amount) if committed == "seller" else int(tw.buyer_payout_amount)
        other = int(tw.buyer_payout_amount) if committed == "seller" else int(tw.seller_payout_amount)
        hv.log(CASE, f"{tag}: the {committed} gets its whole escrow back minus the payout fee; the other party receives nothing from escrow",
               got == escrow - fee and other == 0, {"refund": got, "other": other, "escrow": escrow, "payout_fee": fee})
        flow.until(winner_node, tid, "is_payout_unlocked", f"{tag}: refund unlocked", timeout=2400)
        # finding 1: the party whose deposit never committed gets its funds back by itself: no CompleteTrade, no restart.
        # Since 0030 this is a recovery spend of the largest uncommitted deposit input to the loser's own wallet (it pays a
        # network fee within the recovery-fee limit), released once buried. The 0028 expectations (balance exactly as
        # before, "released ... deposit input(s)" log line) were replaced here after -final0033 (FAIL rows kept).
        loser_key = "alice" if committed == "seller" else "bob"
        t0 = time.time()
        rs = None
        while time.time() - t0 < 1800:
            rs = recovery_state(loser_key, tid)
            if rs and rs["state"] in ("RELEASED", "FINAL"):
                break
            hv.mine(1)
            time.sleep(15)
        after = balances(loser_node)
        cost = loser_before["balance"] - after["balance"]
        lt = loser_node.trade(tid)
        hv.log(CASE, f"{tag}: {loser_name}'s uncommitted deposit inputs recovered automatically (0030 recovery spend RELEASED; balance as before minus one network fee within the 0.05 VEY limit; reservations as before; no close, no restart)",
               bool(rs) and rs["state"] in ("RELEASED", "FINAL") and 0 <= cost <= 5 * 10 ** 10 and after["reserved"] == loser_before["reserved"],
               {"recovery": {k: rs[k] for k in ("state", "sweeps")} if rs else None, "before": loser_before, "after": after, "recovery_fee": cost,
                "seconds_after_refund_unlocked": int(time.time() - t0), "trade_state": lt.state, "payout_state": lt.payout_state})
        spend = loser_node.balances()
        hv.log(CASE, f"{tag}: recovered funds are spendable (available balance covers the deposit minus the recovery fee)",
               int(spend.available_balance) >= loser_before["available"] - 5 * 10 ** 10, {"available_before": loser_before["available"], "available_after": int(spend.available_balance)})
    finally:
        restart_nodes(FLAG_NODES)


def recovery_state(node, tid):
    """The loser's persisted recovery record (Haveno 0029): state, {deposit input key image: sweep hash}, note."""
    raw = hv.hexec(f"cat /home/vey/haveno/{node}/cairnport-deposit-recovery.properties 2>/dev/null || true")
    for line in raw.splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.replace("\\", "") != tid:
            continue
        v = v.replace("\\=", "=").replace("\\:", ":").replace("\\,", ",")
        if v.startswith("v2;"):  # 0033: v2;state;sweeps;updatedMs;candidates;hexes;note
            g = v.split(";", 6)
            v = ";".join([g[1], g[2], g[3], g[6] if len(g) > 6 else ""])
        f = v.split(";", 3)
        sweeps = dict(p.split("=", 1) for p in f[1].split(",") if p) if len(f) > 1 and f[1] else {}
        return {"state": f[0], "sweeps": sweeps, "note": f[3] if len(f) > 3 else ""}
    return None


def tx_full(url, txid):
    r = vey.other(url, "get_transactions", {"txs_hashes": [txid], "decode_as_json": True})
    t = (r.get("txs") or [None])[0]
    if not t:
        return None
    import json
    j = json.loads(t["as_json"])
    return {"hash": txid, "in_pool": t.get("in_pool"), "height": t.get("block_height") if not t.get("in_pool") else None,
            "key_images": [i["key"]["k_image"] for i in j.get("vin", []) if "key" in i], "fee": j.get("rct_signatures", {}).get("txnFee")}


def node_b_pool_tx(txid):
    import json
    r = vey.other(vey.NODE_B, "get_transaction_pool", {})
    for t in r.get("transactions", []) or []:
        if t.get("id_hash") == txid:
            j = json.loads(t["tx_json"])
            return [i["key"]["k_image"] for i in j.get("vin", []) if "key" in i]
    return None


def chain_height():
    return int(vey.daemon("get_info")["height"])


def part_recovery(committed="seller", variant="normal", amount=None):
    """Haveno 0029 (review of e29ead7). One-sided escrow: only `committed`'s deposit is relayed; the arbitrator keeps
    the dropped deposit (as any participant could) and the test hands it to node B, a separate node.
      normal   node B keeps it unrelayed while the loser's recovery spends the deposit's inputs back to its own wallet;
               after recovery node B broadcasts it: refused (inputs already spent); funds released; spend proof recorded.
      race     node B broadcasts it before the recovery's spend and it is mined: recovery must report TRAPPED, never RELEASED.
      outage   the connected daemon (node A) is stopped while recovery re-checks spent flags; recovery retries and
               completes after node A is back, without restarting Haveno.
      restart  the loser's Haveno is killed after the spends are sent and before they are buried; recovery resumes from
               its saved state without a second spend."""
    keep = "maker" if committed == "seller" else "taker"
    loser = "alice" if committed == "seller" else "bob"
    tag = f"recovery {committed}-only {variant}"
    hold = {"normal": "-Dcairnport.test.recoveryHoldSec=120 -Dcairnport.test.recoveryHoldStep=sweep",
            "race": "-Dcairnport.test.recoveryHoldSec=180 -Dcairnport.test.recoveryHoldStep=sweep",
            "outage": "-Dcairnport.test.recoveryHoldSec=45 -Dcairnport.test.recoveryHoldStep=rescan",
            "restart": ""}[variant]
    flag = f"-Dcairnport.test.relayOnlyDeposit={keep}"
    for k in FLAG_NODES:
        hv.node_cmd("stop", k)
    time.sleep(15)
    for k in FLAG_NODES:
        hv.node_cmd("start", k, flag + (" " + hold if k == loser and hold else ""))
        hv.Node(k).ready(timeout=900)
    arb, alice, bob = hv.Node("arbitrator"), hv.Node("alice"), hv.Node("bob")
    winner_node, loser_node = (bob, alice) if committed == "seller" else (alice, bob)
    amounts = {("seller", "normal"): 5.81, ("buyer", "normal"): 5.83, ("seller", "race"): 5.85, ("buyer", "race"): 5.87,
               ("seller", "outage"): 5.89, ("buyer", "outage"): 5.91, ("seller", "restart"): 5.93, ("buyer", "restart"): 5.95}
    try:
        loser_before = balances(loser_node)
        o = flow.post_offer(bob, float(amount) if amount else amounts[(committed, variant)])  # reruns pass a new amount
        tid = flow.take_offer(alice, o.id).trade_id
        kept_attr = "maker_deposit_tx_id" if keep == "maker" else "taker_deposit_tx_id"
        hv.wait(lambda: (tx_info(getattr(alice.trade(tid), kept_attr)) or {}).get("height"), f"{keep} deposit mined", timeout=1200, every=10, mine_each=1)
        hv.mine(12)
        kept_file = hv.hexec(f"cat /home/vey/haveno/arbitrator/cairnport-test-dropped/{tid}.hex 2>/dev/null || true").split()
        dropped_hash, dropped_hex = (kept_file + [None, None])[:2]
        hv.log(CASE, f"{tag}: only the {committed}'s deposit is on chain; the other deposit is kept off-chain (as a participant could)",
               bool(dropped_hex) and tx_info(dropped_hash) is None, {"dropped_deposit": dropped_hash})
        opened, last = None, None
        t0 = time.time()
        while time.time() - t0 < 900 and not opened:
            try:
                winner_node.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
                opened = committed
            except Exception as e:
                last = (getattr(e, "details", lambda: str(e))() or str(e))[:300]
                hv.mine(1)
                time.sleep(20)
        hv.log(CASE, f"{tag}: the {committed} opens a dispute (the refund needs a dispute and the arbitrator's decision)", opened is not None, opened or last)
        if not opened:
            return
        # fee0029s race: the arbitrator nacked the first DisputeOpenedMessage ("Multisig import still needed ... after
        # already importing") and the winner closed the dispute; Haveno lets it be opened again, so retry
        arb_sees = lambda: any(d.trade_id == tid for d in arb.call("disputes", "GetDisputes", pb.GetDisputesRequest()).disputes)
        for attempt in range(6):
            try:
                hv.wait(arb_sees, "arbitrator sees dispute", timeout=150, every=6)
                break
            except TimeoutError:
                nack = hv.hexec(f"grep 'DisputeOpenedMessage was nacked' /home/vey/haveno/{'bob' if committed == 'seller' else 'alice'}/haveno.log | grep -c {tid} || true").strip()
                print(f"dispute not seen by the arbitrator (nacks so far: {nack}); opening again", flush=True)
                hv.mine(1)
                try:
                    winner_node.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
                except Exception as e:
                    print("reopen:", (getattr(e, "details", lambda: str(e))() or str(e))[:200], flush=True)
        hv.wait(arb_sees, "arbitrator sees dispute", timeout=60, every=6)
        arb.call("disputes", "ResolveDispute", pb.ResolveDisputeRequest(trade_id=tid, winner=winner(committed.upper()), reason=reason("OTHER"),
                                                                       summary_notes=f"s15 refund of the only committed deposit ({committed})"), timeout=900, retries=1)
        flow.until(winner_node, tid, "is_payout_published", f"{tag}: refund published", timeout=2400, mine_each=0)
        tw = winner_node.trade(tid)
        amount = int(tw.amount)
        escrow = amount + agreed_deposit(amount, o.seller_security_deposit_pct) if committed == "seller" else agreed_deposit(amount, o.buyer_security_deposit_pct)
        fee = int(tw.buyer_payout_tx_fee) + int(tw.seller_payout_tx_fee)
        got = int(tw.seller_payout_amount) if committed == "seller" else int(tw.buyer_payout_amount)
        hv.log(CASE, f"{tag}: arbitrator's ruling refunds the {committed}'s whole escrow minus the payout fee", got == escrow - fee,
               {"refund": got, "escrow": escrow, "payout_fee": fee})

        # the refund confirms one block at a time; recovery starts on the loser once it is confirmed
        dep_kis = None
        if variant in ("normal", "race"):
            hv.wait(lambda: "recovery holding" in hv.hexec(f"grep 'recovery holding' /home/vey/haveno/{loser}/haveno.log | grep {tid} || true"),
                    "loser's recovery reaches the spend step (held)", timeout=1200, every=6, mine_each=1)
            if variant == "normal":
                r = vey.other(vey.NODE_B, "send_raw_transaction", {"tx_as_hex": dropped_hex, "do_not_relay": True})
                dep_kis = node_b_pool_tx(dropped_hash)
                hv.log(CASE, f"{tag}: node B (a separate node) holds the signed deposit, unrelayed, before recovery",
                       r.get("status") == "OK" and bool(dep_kis), {"node_b": {k: r.get(k) for k in ("status", "reason", "double_spend")}, "deposit_key_images": dep_kis})
            else:
                r = vey.other(vey.NODE_B, "send_raw_transaction", {"tx_as_hex": dropped_hex, "do_not_relay": False})
                hv.log(CASE, f"{tag}: node B broadcasts the kept deposit before the recovery's spend", r.get("status") == "OK",
                       {k: r.get(k) for k in ("status", "reason", "double_spend")})
                hv.wait(lambda: (tx_info(dropped_hash) or {}).get("height"), "late deposit mined", timeout=600, every=6, mine_each=1)
                hv.mine(2)
                hv.wait(lambda: (recovery_state(loser, tid) or {}).get("state") == "TRAPPED", "recovery reports TRAPPED", timeout=900, every=10, mine_each=1)
                rs = recovery_state(loser, tid)
                released = hv.hexec(f"grep -c 'RELEASED.*' /home/vey/haveno/{loser}/haveno.log | head -1; grep 'Cairnport recovery for' /home/vey/haveno/{loser}/haveno.log | grep -c '{tid.split('-')[0]}: RELEASED' || true").strip().splitlines()[-1]
                hv.log(CASE, f"{tag}: deposit mined after the refund: recovery reports TRAPPED and does not declare the funds released",
                       rs["state"] == "TRAPPED" and released in ("", "0"), {"recovery": rs, "late_deposit": tx_info(dropped_hash), "released_lines": released})
                hv.mine(12)
                rs2 = recovery_state(loser, tid)
                hv.log(CASE, f"{tag}: still TRAPPED 12 blocks later (never released while the deposit is valid)", rs2["state"] == "TRAPPED", rs2)
                return

        # spends sent; for restart, kill and restart the loser before they are buried
        hv.wait(lambda: (recovery_state(loser, tid) or {}).get("state") in ("SWEEP_SENT", "SWEEP_CONFIRMED", "RELEASED"),
                "recovery spends sent", timeout=1200, every=6, mine_each=1)
        rs = recovery_state(loser, tid)
        hv.log(CASE, f"{tag}: recovery spent every deposit input back to the loser's wallet", rs["state"] in ("SWEEP_SENT", "SWEEP_CONFIRMED", "RELEASED") and len(rs["sweeps"]) >= 1, rs)
        mid = balances(loser_node)
        hv.log(CASE, f"{tag}: not declared released while the spends are not buried", rs["state"] != "RELEASED", {"recovery": rs, "balances": mid})
        if variant == "restart":
            before_restart = dict(rs["sweeps"])
            hv.node_cmd("kill", loser)
            time.sleep(5)
            hv.node_cmd("start", loser)
            loser_node = hv.Node(loser)
            loser_node.ready(timeout=900)
            hv.log(CASE, f"{tag}: loser killed and restarted mid-recovery", True, {"state_before": rs["state"]})
        if variant == "outage":
            hv.wait(lambda: "before rescan" in hv.hexec(f"grep 'recovery holding' /home/vey/haveno/{loser}/haveno.log | grep {tid} || true"),
                    "recovery reaches the rescan step (held)", timeout=2400, every=6, mine_each=1)
            hv.sh("docker stop cairnport-vey-testnet-vey-node-a-1")
            t_stop = time.time()
            time.sleep(120)
            failed = hv.hexec(f"grep 'Cairnport recovery for' /home/vey/haveno/{loser}/haveno.log | grep 'step failed' | grep -c {tid.split('-')[0]} || true").strip()
            st = recovery_state(loser, tid)
            hv.sh("docker start cairnport-vey-testnet-vey-node-a-1")
            def node_a_up():  # fee0029s: chain_height() raised while node A was still starting (FAIL kept)
                try:
                    return chain_height() > 0
                except Exception:
                    return False
            hv.wait(node_a_up, "node A back", timeout=300, every=5)
            hv.log(CASE, f"{tag}: node A stopped during the rescan step: the step fails and recovery stays pending (not released)",
                   failed not in ("", "0") and st["state"] == "SWEEP_CONFIRMED", {"failed_lines": failed, "state_during_outage": st["state"], "outage_s": int(time.time() - t_stop)})
        hv.wait(lambda: (recovery_state(loser, tid) or {}).get("state") == "RELEASED", "recovery RELEASED", timeout=3600, every=8, mine_each=1)
        rs = recovery_state(loser, tid)
        hv.log(CASE, f"{tag}: recovery RELEASED by itself (no close{', no Haveno restart' if variant != 'restart' else ''})", True, rs)
        if variant == "restart":
            hv.log(CASE, f"{tag}: the restart did not cause a second spend (same spends before and after)", rs["sweeps"] == before_restart,
                   {"before": before_restart, "after": rs["sweeps"]})

        # finding 3: the released outputs are spent by a confirmed tx whose inputs are exactly the deposit's inputs
        h = chain_height()
        proof = []
        for ki, sh_ in rs["sweeps"].items():
            t = tx_full(vey.NODE, sh_)
            proof.append({"deposit_input_key_image": ki, "spend_tx": sh_, "spend_tx_key_images": t and t["key_images"],
                          "height": t and t["height"], "confirmations": (h - t["height"]) if t and t["height"] else None, "fee": t and t["fee"]})
        ok = all(p["spend_tx_key_images"] == [p["deposit_input_key_image"]] and p["confirmations"] and p["confirmations"] >= 10 for p in proof)
        if dep_kis is not None:
            ok = ok and sorted(dep_kis) == sorted(rs["sweeps"].keys())
        hv.log(CASE, f"{tag}: confirmed transactions spend exactly the released outputs (the deposit's inputs)", ok,
               {"spends": proof, "deposit_key_images_from_node_b": dep_kis})
        fees = sum(int(p["fee"] or 0) for p in proof)
        after = balances(loser_node)
        hv.log(CASE, f"{tag}: loser's funds as before the trade minus only the recovery spend fees; nothing reserved for the trade",
               after["balance"] == loser_before["balance"] - fees and after["reserved"] == loser_before["reserved"],
               {"before": loser_before, "after": after, "spend_fees": fees})
        if variant == "normal":
            outs = []
            for url, name in ((vey.NODE_B, "node B"), (vey.NODE, "node A")):
                r = vey.other(url, "send_raw_transaction", {"tx_as_hex": dropped_hex, "do_not_relay": False})
                outs.append({"node": name, **{k: r.get(k) for k in ("status", "reason", "double_spend")}})
            hv.mine(3)
            # node B may still list its own unrelayed copy, so its answer is recorded; what matters is that the deposit
            # is refused as a double spend where it would be mined and never reaches the chain
            hv.log(CASE, f"{tag}: the kept deposit broadcast after recovery is refused (double spend) and never mined",
                   outs[1]["status"] != "OK" and tx_info(dropped_hash) is None, {"broadcast": outs, "deposit_on_chain": tx_info(dropped_hash)})
    finally:
        restart_nodes(FLAG_NODES)


def part_payoutevict(variant="quick"):
    """Finding 5: a published payout evicted from every pool is broadcast again as the identical signed tx (Haveno 0029).
    variant=long: the re-broadcast is held for 6 blocks (test-only -Dcairnport.test.payoutRebroadcastSkipBlocks), longer
    than Haveno's 3-block revert window. The trade must not revert or build a replacement payout."""
    long_ = variant == "long"
    tag = "payout evicted" + (" for 6 blocks" if long_ else "")
    n = restart_nodes(FLAG_NODES, "-Dcairnport.test.payoutRebroadcastSkipBlocks=6") if long_ else flow.nodes()
    alice, bob = n["alice"], n["bob"]
    try:
        o = flow.post_offer(bob, float(os.environ.get("S15_AMOUNT_BASE", 0)) + (5.99 if long_ else 5.97))
        tid = flow.take_offer(alice, o.id).trade_id
        flow.until(alice, tid, "is_deposits_unlocked", f"{tag}: deposits unlocked", timeout=1800)
        confirm_payment_sent(alice, tid)
        flow.until(bob, tid, "is_payment_sent", f"{tag}: seller sees payment sent", timeout=1800, mine_each=0)
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=1500)
        t = flow.until(alice, tid, "is_payout_published", f"{tag}: payout published", timeout=2400, mine_each=0)
        pid = t.payout_tx_id
        before = tx_full(vey.NODE, pid)
        for url in (vey.NODE, vey.NODE_B):
            vey.call(url, "flush_txpool", {"txids": [pid]})
        gone = tx_full(vey.NODE, pid) is None and tx_full(vey.NODE_B, pid) is None
        hv.log(CASE, f"{tag}: payout removed from both nodes' pools (as after a long congestion: pool lifetime 3 days)", gone, {"payout": pid, "before": before})
        states = []
        if long_:
            for _ in range(6):  # 6 blocks without the payout, one at a time
                hv.mine(1)
                time.sleep(20)
                states.append([alice.trade(tid).payout_state, bob.trade(tid).payout_state])
            missing = all(tx_full(u, pid) is None for u in (vey.NODE, vey.NODE_B))
            hv.log(CASE, f"{tag}: payout still missing after 6 blocks (re-broadcast held)", missing, {"payout": pid})
        else:
            hv.mine(1)  # a block without the payout
        hv.wait(lambda: "re-broadcast the identical signed transaction" in hv.hexec(f"grep 'payout {pid}' /home/vey/haveno/*/haveno.log || true"),
                "Haveno re-broadcasts the payout", timeout=900, every=6, mine_each=1 if long_ else 0)
        back = tx_full(vey.NODE, pid) or tx_full(vey.NODE_B, pid)
        who = hv.hexec(f"grep -l 'payout {pid}' /home/vey/haveno/*/haveno.log || true").split()
        hv.log(CASE, f"{tag}: the identical signed payout (same hash) is back in the pool or mined; no replacement payout", back is not None,
               {"payout": pid, "back": back, "rebroadcast_by": [w.split('/')[4] for w in who]})
        hv.wait(lambda: alice.trade(tid).payout_state in ("PAYOUT_CONFIRMED", "PAYOUT_UNLOCKED"), f"{tag}: payout confirmed", timeout=1800, every=6, mine_each=1)
        t = alice.trade(tid)
        reverted = hv.hexec(f"grep -h 'Reverting state of .* {tid}\\|Resetting missing or failed payout tx after payout error for .* {tid}' /home/vey/haveno/*/haveno.log | head -3 || true").strip()
        kept = hv.hexec(f"grep -h 'payout {pid} .*not reverting state' /home/vey/haveno/*/haveno.log | head -2 | cut -c1-240 || true").strip()
        hv.log(CASE, f"{tag}: the confirmed payout is the original one; no state revert and no replacement built",
               t.payout_tx_id == pid and not reverted and all("UNPUBLISHED" not in x for st in states for x in st),
               {"payout": t.payout_tx_id, "payout_states_per_block": states, "revert_log": reverted, "guard_log": kept})
        flow.payout_check(CASE + f" {tag}", t)
    finally:
        if long_:
            restart_nodes(FLAG_NODES)


def part_arbrestart():
    """Finding 2: the arbitrator restarts after the maker's DepositRequest and before the taker's. The relay check must be
    rebuilt from the deposit txs (log line) or the trade must stop with nothing relayed."""
    tag = "arbitrator restart between deposits"
    n = restart_nodes(("alice",), "-Dcairnport.test.delayDepositRequestSec=150")  # fee0029: 240 s outlasted the 180 s protocol timeout
    arb, alice, bob = n["arbitrator"], n["alice"], n["bob"]
    try:
        a_before, b_before = balances(alice), balances(bob)
        o = flow.post_offer(bob, 6.77)  # fee0029 used 6.65 (its offer re-opened and stays open)
        import threading
        res = {}
        def take():
            try:
                res["trade"] = flow.take_offer(alice, o.id).trade_id
            except Exception as e:
                res["error"] = (getattr(e, "details", lambda: str(e))() or str(e))[:400]
        th = threading.Thread(target=take, daemon=True)
        th.start()
        hv.wait(lambda: "holding the taker DepositRequest" in hv.hexec(f"grep 'holding the taker DepositRequest' /home/vey/haveno/alice/haveno.log | grep {o.id[:8]} || true"),
                "taker holds its DepositRequest", timeout=600, every=5)
        maker_seen = hv.hexec(f"grep -c 'waiting for deposit request from taker for trade {o.id}' /home/vey/haveno/arbitrator/haveno.log || true").strip()
        hv.log(CASE, f"{tag}: arbitrator has the maker's deposit request and waits for the taker's", maker_seen not in ("", "0"), {"log_lines": maker_seen})
        hv.node_cmd("kill", "arbitrator")  # fee0029b: kill (faster than a graceful stop), so it is back within the hold
        time.sleep(3)
        hv.node_cmd("start", "arbitrator")
        arb = hv.Node("arbitrator")
        arb.ready(timeout=900)
        hv.log(CASE, f"{tag}: arbitrator restarted while the taker's request was held", True, None)
        th.join(timeout=1800)
        time.sleep(60)
        rebuilt = hv.hexec(f"grep 'rebuilt from the pool before relay' /home/vey/haveno/arbitrator/haveno.log | grep -c {o.id} || true").strip()
        refused = hv.hexec(f"grep 'neither deposit was relayed' /home/vey/haveno/arbitrator/haveno.log | grep -c {o.id} || true").strip()
        published = hv.hexec(f"grep -c 'Arbitrator published deposit txs for trade {o.id}' /home/vey/haveno/arbitrator/haveno.log || true").strip()
        tid = res.get("trade")
        if published not in ("", "0"):
            ok = rebuilt not in ("", "0") and int(rebuilt) >= 2
            hv.log(CASE, f"{tag}: deposits relayed only after both fees were rebuilt from the pool", ok,
                   {"rebuilt_lines": rebuilt, "published": published, "take": res})
            flow.until(alice, tid, "is_deposits_unlocked", f"{tag}: deposits unlocked", timeout=1800)
            breakdown(tag, alice, bob, tid, o, {"rate_per_byte": 0})
            complete(tag, alice, bob, tid)
        else:
            mk = None
            hv.log(CASE, f"{tag}: trade stopped and nothing relayed", True, {"refused_lines": refused, "take": res})
            time.sleep(120)
            a_after, b_after = balances(alice), balances(bob)
            # fee0029: compared bob's balance alone, but the maker's offer re-opens after a failed take and its funds
            # are reserved for it again (balance moves to reserved; FAIL kept). Totals must be unchanged, and the
            # offer open again.
            total = lambda b: b["balance"] + b["reserved"]
            hv.log(CASE, f"{tag}: no funds lost: taker unchanged, maker's total unchanged and its offer open again",
                   a_after == a_before and total(b_after) == total(b_before) and offer_open(bob, o.id),
                   {"alice": [a_before, a_after], "bob_total": [total(b_before), total(b_after)], "offer_open": offer_open(bob, o.id)})
    finally:
        restart_nodes(("alice",))


def part_droprecord(role="maker"):
    """Finding 2: if a depositor's saved fee record is missing at relay time, nothing is relayed (Haveno 0028; the record
    is dropped with the test-only -Dcairnport.test.dropDepositFeeRecord on the arbitrator)."""
    tag = f"relay check with the {role}'s fee record missing"
    n = restart_nodes(("arbitrator",), f"-Dcairnport.test.dropDepositFeeRecord={role}")
    arb, alice, bob = n["arbitrator"], n["alice"], n["bob"]
    total = lambda b: b["balance"] + b["reserved"]
    try:
        a_before, b_before = balances(alice), balances(bob)
        o = flow.post_offer(bob, 6.25 if role == "maker" else 6.27)  # fee0028b used 6.53/6.57
        try:
            tid = flow.take_offer(alice, o.id).trade_id
            err = None
        except Exception as e:
            tid, err = None, (getattr(e, "details", lambda: str(e))() or str(e))
        refused = hv.hexec(f"grep -h 'no verified fee recorded for the {role} deposit of {o.id}' /home/vey/haveno/arbitrator/haveno.log | head -1 | cut -c1-260").strip()
        published = hv.hexec(f"grep -c 'Arbitrator published deposit txs for trade {o.id}' /home/vey/haveno/arbitrator/haveno.log || true").strip()
        hv.log(CASE, f"{tag}: arbitrator stops before relaying", tid is None and bool(refused) and published in ("", "0"),
               {"take_error": (err or "")[:300], "arbitrator_log": refused, "published_lines": published})
        time.sleep(120)
        hv.mine(2)
        a_after, b_after = balances(alice), balances(bob)
        hv.log(CASE, f"{tag}: no funds lost: taker unchanged, maker's total unchanged and its offer open again",
               a_after == a_before and total(b_after) == total(b_before) and offer_open(bob, o.id),
               {"alice": [a_before, a_after], "bob_total": [total(b_before), total(b_after)], "offer_open": offer_open(bob, o.id)})
    finally:
        restart_nodes(("arbitrator",))


def approvals_file(node):
    return hv.hexec(f"cat /home/vey/haveno/{node}/cairnport-fee-approvals.properties 2>/dev/null | grep -v '^#' || true").strip()


def take_raw(alice, offer_id, approval, wait_visible=True):
    acct = flow.accounts()["alice"]
    if wait_visible:  # fee0029: took before the offer was on the buyer's book ("not found"; test bug, FAIL kept)
        hv.wait(lambda: any(x.id == offer_id for x in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code="BTC")).offers),
                "offer visible to the buyer", timeout=1200, every=10)
    # fee0029b: the offer was briefly reserved after a previous attempt ("temporarily unavailable", "offer taken") and
    # quick retries hit Haveno's 3 TakeOffer calls per minute; those are infrastructure answers, so wait and retry
    transient = ("temporarily unavailable", "takeoffer calls", "offer taken")
    err = None
    for attempt in range(8):
        time.sleep(25)
        try:
            r = alice.call("trades", "TakeOffer", pb.TakeOfferRequest(offer_id=offer_id, payment_account_id=acct, approved_max_deposit_fee=approval), timeout=900, retries=1)
            if r.HasField("failure_reason") and r.failure_reason.description:
                err = r.failure_reason.description
            else:
                return r.trade.trade_id, None
        except Exception as e:
            err = (getattr(e, "details", lambda: str(e))() or str(e))
        if not any(x in err.lower() for x in transient):
            return None, err
        hv.log("infra", "approval test: take retried after a transient answer", None, err[:160])
    return None, err


def part_approval():
    """Finding 3: approval expiry, revocation and retry (Haveno 0028)."""
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]

    # (a) an approved take refused by a fee limit, then an unapproved retry: the retry must not reuse the approval
    o = flow.post_offer(bob, float(os.environ.get("S15_AMOUNT_BASE", 0)) + 6.31)
    tid, err = take_raw(alice, o.id, 1)
    hv.log(CASE, "approval a: approved take refused by the fee limit (approval 1 atomic unit)", tid is None and "exceeds the limit" in (err or ""), (err or "")[:300])
    hv.log(CASE, "approval a: the refused take's approval was revoked", o.id not in approvals_file("alice"), approvals_file("alice")[:300])
    tid, err = take_raw(alice, o.id, 0)
    hv.log(CASE, "approval a: unapproved retry refused (needs a new approval)", tid is None and "needs the user's approval" in (err or ""), (err or "")[:300])

    # (b) an approved take that fails for another reason (maker offline), then an unapproved retry
    o2 = flow.post_offer(bob, float(os.environ.get("S15_AMOUNT_BASE", 0)) + 6.33)
    hv.wait(lambda: any(x.id == o2.id for x in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code="BTC")).offers),
            "offer visible", timeout=300, every=5)
    ok_approval = flow.default_approval(alice, 6.33)
    # fee0029: the maker was stopped to make the take fail, but its offers did not come back on the book after its restart
    # (test design, FAIL kept); the arbitrator is stopped instead, so the offer stays on the book
    hv.node_cmd("stop", "arbitrator")
    time.sleep(20)
    tid, err = take_raw(alice, o2.id, ok_approval)
    hv.log(CASE, "approval b: approved take fails while the arbitrator is offline", tid is None, (err or "")[:300])
    stored = approvals_file("alice")
    hv.log(CASE, "approval b: that approval is stored with role and time", o2.id in stored and ",taker," in stored, stored[:300])
    hv.node_cmd("start", "arbitrator")
    hv.Node("arbitrator").ready(timeout=900)
    tid, err = take_raw(alice, o2.id, 0)
    hv.log(CASE, "approval b: unapproved retry refused; the earlier approval was not reused", tid is None and "needs the user's approval" in (err or ""), (err or "")[:300])
    hv.log(CASE, "approval b: the unapproved request revoked the stored approval", o2.id not in approvals_file("alice"), approvals_file("alice")[:300])

    # (c) as (b), with a taker restart between the approved attempt and the unapproved retry; then an approved take works
    o3 = flow.post_offer(bob, float(os.environ.get("S15_AMOUNT_BASE", 0)) + 6.35)
    hv.wait(lambda: any(x.id == o3.id for x in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code="BTC")).offers),
            "offer visible", timeout=300, every=5)
    ok_approval = flow.default_approval(alice, 6.35)
    hv.node_cmd("stop", "arbitrator")
    time.sleep(20)
    tid, err = take_raw(alice, o3.id, ok_approval)
    hv.log(CASE, "approval c: approved take fails while the arbitrator is offline", tid is None, (err or "")[:300])
    n = restart_nodes(("alice",))
    alice = n["alice"]
    hv.log(CASE, "approval c: approval survived the taker restart (stored with time, so expiry still applies)", o3.id in approvals_file("alice"), approvals_file("alice")[:300])
    hv.node_cmd("start", "arbitrator")
    hv.Node("arbitrator").ready(timeout=900)
    tid, err = take_raw(alice, o3.id, 0)
    hv.log(CASE, "approval c: after the restart, the unapproved retry is refused", tid is None and "needs the user's approval" in (err or ""), (err or "")[:300])
    # fee0028b: the unapproved retry had already used up the maker's approval (consumed when the maker created its
    # deposit), so this take failed (FAIL kept); since 0028c the maker's approval is consumed only when its deposit is committed
    tid, err = take_raw(alice, o3.id, ok_approval)
    hv.log(CASE, "approval c: a fresh approval then takes the offer", tid is not None, err and err[:300])
    if tid:
        flow.until(alice, tid, "is_deposits_unlocked", "approval c: deposits unlocked", timeout=1800)
        hv.log(CASE, "approval c: the used approval is consumed", o3.id not in approvals_file("alice"), approvals_file("alice")[:300])
        hv.log(CASE, "approval c: the maker's approval is consumed once its deposit is committed (not by the failed attempts before)",
               o3.id not in approvals_file("bob"), approvals_file("bob")[:300])
        complete("approval c", alice, bob, tid)

    # (d) maker approval expiry: bob runs with a 60 s maker approval lifetime
    n = restart_nodes(("bob",), "-Dcairnport.makerApprovalTtlSec=60")
    alice, bob = n["alice"], n["bob"]
    try:
        o4 = flow.post_offer(bob, 6.51)
        time.sleep(90)
        tid, err = take_raw(alice, o4.id, flow.default_approval(alice, 6.51))
        expired = hv.hexec(f"grep -c 'approval for {o4.id} revoked: expired' /home/vey/haveno/bob/haveno.log || true").strip()
        hv.log(CASE, "approval d: take of an offer whose maker approval expired is stopped before the maker's deposit",
               tid is None and expired not in ("", "0"), {"error": (err or "")[:300], "maker_log_expired": expired, "trade": tid})
        # (e) cancel revokes: the maker cancels the offer and its approval is removed
        o5 = flow.post_offer(bob, 6.55)
        had = o5.id in approvals_file("bob")
        bob.call("offers", "CancelOffer", pb.CancelOfferRequest(id=o5.id))
        time.sleep(10)
        hv.log(CASE, "approval e: cancelling an offer revokes its maker approval", had and o5.id not in approvals_file("bob"), {"had": had})
    finally:
        restart_nodes(("bob",))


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
            msg = (getattr(e, "details", lambda: str(e))() or str(e))
            # final0036: below the minimum trade size the deposit fee exceeds the 2% limit; the trade stops before any
            # deposit. That is the limit working (earlier runs logged it as FAIL; those rows are kept)
            refused = "exceeds the limit" in msg and "before any deposit" in msg
            hv.log(CASE, f"small {amt}: " + ("deposit fee over the 2% limit: refused before any deposit (minimum trade size)" if refused else "trade taken"),
                   "refusal" if refused else False, msg[:300])
            try:
                bob.call("offers", "CancelOffer", pb.CancelOfferRequest(id=o.id), timeout=300)
            except Exception:
                pass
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
    parts = {"quote": part_quote, "load": part_load, "oneside": part_oneside, "small": part_small,
             "arbrestart": part_arbrestart, "approval": part_approval, "droprecord": part_droprecord, "recovery": part_recovery, "payoutevict": part_payoutevict}
    parts[part](*sys.argv[2:])
