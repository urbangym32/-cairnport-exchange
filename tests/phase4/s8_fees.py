"""Scenario 8: fees.
 A. Sustained fee pressure: higher-fee traffic keeps blocks full and the pool backlogged for the whole
    trade (deposit to payout unlock, typically 40+ blocks). Recipient amounts must still equal the
    agreed terms minus each party's share of the payout fee, and the guard's recorded allocation
    (pre-fee terms) must match the contract.
 C. Fee rise driven by the chain mid-trade: the trade is agreed and funded with an empty pool and empty
    blocks; then sustained traffic fills blocks and backlogs the pool before the payout. wallet2 picks a
    higher fee tier on its own when recent blocks are full or the pool is backlogged (adjust_priority),
    so the payout fee rises. Recipient amounts must still equal the agreed terms minus each party's share.
 B. A payout fee above the configured cap is refused rather than taken from the recipients: the
    seller is restarted with a test cap below the actual fee, must refuse to sign, and no payout may
    appear; restarted with the normal cap, the same agreed amounts settle."""
import os
import time

import chain
import flow
import hv
import vey

pb = hv.pb


def part_a():
    case = "s8a-sustained-fee-pressure"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    est0 = vey.daemon("get_fee_estimate")
    # Run 7 mined every 40 s and 8 of 9 blocks were empty (kept as FAIL), most likely because with Dandelion++ a new tx stays in
    # the stem phase, where it is not eligible for a block template, until its embargo ends. Mining every 150 s
    # lets the backlog fluff first.
    chain.Traffic.prime()  # run13: spendable inputs first (runs 8 and 12 ran dry late in the run)
    # final0019 (FAIL kept): sends never failed, but start_mining overshoots 2-7 blocks per call, so once the backlog
    # was below that many blocks the extra blocks were empty, and only one block per interval was sampled.
    # From final0019b: mine only when the pool holds >= 5 full blocks (87 txs each) and count every block.
    traffic = chain.Traffic(block_secs=60, min_backlog=450)
    traffic.start()
    time.sleep(330)  # build a backlog before the trade starts
    hv.log(case, "traffic running before trade", None, {"sent": traffic.sent, "blocks": traffic.blocks[-3:]})
    try:
        amt = float(os.environ.get("S8_AMOUNT_A", "6.87"))  # 6.81 left open by final0019b, 6.85 by final0021 (same-amount trades are refused as ambiguous: final0022 FAIL kept)
        oid = flow.post_offer(bob, amt).id
        try:
            tid = flow.take_offer(alice, oid).trade_id
        except hv.grpc.RpcError as e:
            # final0036: under top-tier load the deposit fee exceeds the unchanged limit; the trade stops before any deposit
            if "exceeds the limit" in (e.details() or "") and "before any deposit" in (e.details() or ""):
                hv.log(case, "deposit fee over the limit under load: trade stopped before any deposit (fee limit unchanged)", "refusal",
                       {"error": (e.details() or "")[-400:], "blocks": traffic.blocks[-3:]})
                try:
                    bob.call("offers", "CancelOffer", pb.CancelOfferRequest(id=oid), timeout=300)
                except hv.grpc.RpcError:
                    pass
                return None
            raise
        t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked under load", timeout=3600, mine_each=0)
        hv.log(case, "deposits unlocked under load", True, {"buyer_deposit_fee": int(t.buyer_deposit_tx_fee), "seller_deposit_fee": int(t.seller_deposit_tx_fee)})
        alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
        flow.until(bob, tid, "is_payment_sent", "seller sees payment", timeout=900, mine_each=0)
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600)
        t = flow.until(alice, tid, "is_payout_published", "payout under load", timeout=2400, mine_each=0)
        flow.payout_check(case, t)
        fee = int(t.buyer_payout_tx_fee) + int(t.seller_payout_tx_fee)
        hv.log(case, "payout fee within cap under load", fee <= 50_000_000_000, {"payout_fee": fee, "cap": 50_000_000_000})
        t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked under load", timeout=3600, mine_each=0)
    finally:
        traffic.stop()
    blocks = traffic.all_blocks()
    full = [b for b in blocks if b["txs"] > 5]
    hv.log(case, "blocks stayed loaded through the trade", len(full) >= 0.8 * max(1, len(blocks)),
           {"blocks": len(blocks), "loaded_blocks": len(full), "sent": traffic.sent, "errors": traffic.errors,
            "every_block": [(b["h"], b["txs"]) for b in blocks],
            "per_block": [(b["h"], b["txs"], b.get("sent"), b.get("errors"), b.get("last_error")) for b in traffic.blocks],
            "fee_est_before": est0.get("fees")})
    alloc = [p.get("allocation") for p in (hv.safety_state("alice", tid) or {}).get("payouts", [])]
    amount, bd, sd = int(t.amount), int(t.buyer_security_deposit), int(t.seller_security_deposit)
    want = f"buyer=*:{amount + bd};seller=*:{sd}"
    ok = bool(alloc) and all(a.split(";")[0].endswith(f":{amount + bd}") and a.split(";")[1].endswith(f":{sd}") for a in alloc)
    hv.log(case, "guard allocation equals contract terms (fee not folded into agreed amounts)", ok, alloc, want)
    vey.settle(hv.miner_address(), timeout=1800)
    return tid


NO_LOAD_PAYOUT_FEE = 2_703_600_000  # s1 run12 on the same build (no traffic): buyer 1,351,800,000 + seller 1,351,800,000


def part_c():
    case = "s8c-fee-rise-mid-trade"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    vey.settle(hv.miner_address(), timeout=1800)
    hv.mine(12)  # last 10 blocks empty, so wallet2 starts at its low tier
    tid = flow.take_offer(alice, flow.post_offer(bob, float(os.environ.get("S8_AMOUNT_C", "6.61"))).id).trade_id
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked without load", timeout=1800)
    hv.log(case, "trade agreed and funded with an empty pool", True, {"trade": tid, "pool_txs": vey.pool_size(vey.NODE)})
    traffic = chain.Traffic(block_secs=150)
    traffic.start()
    try:
        time.sleep(330)  # full blocks and a backlog before the payout is built
        hv.log(case, "traffic running after the trade was agreed", None, {"sent": traffic.sent, "blocks": traffic.blocks[-3:]})
        alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
        flow.until(bob, tid, "is_payment_sent", "seller sees payment", timeout=900, mine_each=0)
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600)
        t = flow.until(alice, tid, "is_payout_published", "payout under load", timeout=2400, mine_each=0)
    finally:
        traffic.stop()
    fee = int(t.buyer_payout_tx_fee) + int(t.seller_payout_tx_fee)
    hv.log(case, "payout fee rose with the chain load (at least 2x the no-load payout fee on this build)", fee >= 2 * NO_LOAD_PAYOUT_FEE,
           {"payout_fee": fee, "no_load_payout_fee_s1_run12": NO_LOAD_PAYOUT_FEE, "ratio": round(fee / NO_LOAD_PAYOUT_FEE, 2),
            "blocks_during_load": traffic.blocks[:3]})
    flow.payout_check(case, t)
    hv.log(case, "payout fee within cap", fee <= 50_000_000_000, {"payout_fee": fee, "cap": 50_000_000_000})
    alloc = [p.get("allocation") for p in (hv.safety_state("alice", tid) or {}).get("payouts", [])]
    amount, bd, sd = int(t.amount), int(t.buyer_security_deposit), int(t.seller_security_deposit)
    ok = bool(alloc) and all(a.split(";")[0].endswith(f":{amount + bd}") and a.split(";")[1].endswith(f":{sd}") for a in alloc)
    hv.log(case, "guard allocation equals contract terms (fee rise not folded into agreed amounts)", ok, alloc, f"buyer=*:{amount + bd};seller=*:{sd}")
    vey.settle(hv.miner_address(), timeout=1800)
    return tid


def part_b(low_cap=1_000_000_000):
    case = "s8b-fee-cap-refusal"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid = flow.take_offer(alice, flow.post_offer(bob, float(os.environ.get("S8_AMOUNT_B", "6.71"))).id).trade_id  # distinct amount per run (same-amount takes are refused)
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    hv.node_cmd("stop", "bob")
    time.sleep(20)
    hv.node_cmd("kill", "bob")
    hv.node_cmd("start", "bob", f"-Dcairnport.maxPayoutFee={low_cap}")  # appended: keeps the witness setting (the replaced options dropped it, s8b finding)
    hv.Node("bob").ready(timeout=900)
    bob = hv.Node("bob")
    hv.log(case, "seller restarted with a test fee cap below the payout fee", True, {"cap": low_cap})
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment", timeout=900, mine_each=0)
    err = None
    try:
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600, retries=1)
    except hv.grpc.RpcError as e:
        err = e.details()
    try:
        hv.wait(lambda: alice.trade(tid).is_payout_published, "payout (must not happen)", timeout=240, every=8, mine_each=1)
        published = True
    except TimeoutError:
        published = False
    log = hv.hexec("grep -h 'exceeds the cap' /home/vey/haveno/bob.out | tail -2 | cut -c1-300 || true")
    hv.log(case, "seller refuses a payout whose fee exceeds the cap; nothing published", not published and ("exceeds the cap" in (err or "") or "exceeds the cap" in log),
           {"rpc_error": (err or "")[:300], "log": log.strip()[-300:], "published": published})
    hv.node_cmd("stop", "bob")
    time.sleep(20)
    hv.node_cmd("kill", "bob")
    hv.node_cmd("start", "bob")
    hv.Node("bob").ready(timeout=900)
    bob = hv.Node("bob")
    try:
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600, retries=1)
    except hv.grpc.RpcError as e:
        hv.log(case, "seller confirm after normal cap restored", None, e.details()[:300])
    t = flow.until(alice, tid, "is_payout_published", "payout with normal cap", timeout=1500)
    flow.payout_check(case, t)
    hv.log(case, "same agreed amounts settle once the fee is within the cap", True, flow.summary(t))
    return tid


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:] or ["b", "a"]:
        print({"a": part_a, "b": part_b, "c": part_c}[p]())
