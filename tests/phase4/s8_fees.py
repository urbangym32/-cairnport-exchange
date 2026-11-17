"""Scenario 8: fees.
 A. Sustained fee pressure: higher-fee traffic keeps blocks full and the pool backlogged for the whole
    trade (deposit to payout unlock, typically 40+ blocks). Recipient amounts must still equal the
    agreed terms minus each party's share of the payout fee, and the guard's recorded allocation
    (pre-fee terms) must match the contract.
 B. A payout fee above the configured cap is refused rather than taken from the recipients: the
    seller is restarted with a test cap below the actual fee, must refuse to sign, and no payout may
    appear; restarted with the normal cap, the same agreed amounts settle."""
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
    traffic = chain.Traffic(block_secs=150)
    traffic.start()
    time.sleep(330)  # build a backlog before the trade starts
    hv.log(case, "traffic running before trade", None, {"sent": traffic.sent, "blocks": traffic.blocks[-3:]})
    try:
        tid = flow.take_offer(alice, flow.post_offer(bob, 6.81).id).trade_id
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
    full = [b for b in traffic.blocks if b["txs"] > 5]
    hv.log(case, "blocks stayed loaded through the trade", len(full) >= 0.8 * max(1, len(traffic.blocks)),
           {"blocks": len(traffic.blocks), "loaded_blocks": len(full), "sent": traffic.sent, "errors": traffic.errors,
            "first": traffic.blocks[:2], "last": traffic.blocks[-2:], "fee_est_before": est0.get("fees")})
    alloc = [p.get("allocation") for p in (hv.safety_state("alice", tid) or {}).get("payouts", [])]
    amount, bd, sd = int(t.amount), int(t.buyer_security_deposit), int(t.seller_security_deposit)
    want = f"buyer=*:{amount + bd};seller=*:{sd}"
    ok = bool(alloc) and all(a.split(";")[0].endswith(f":{amount + bd}") and a.split(";")[1].endswith(f":{sd}") for a in alloc)
    hv.log(case, "guard allocation equals contract terms (fee not folded into agreed amounts)", ok, alloc, want)
    vey.settle(hv.miner_address(), timeout=1800)
    return tid


def part_b(low_cap=1_000_000_000):
    case = "s8b-fee-cap-refusal"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid = flow.take_offer(alice, flow.post_offer(bob, 6.71).id).trade_id
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    hv.node_cmd("stop", "bob")
    time.sleep(20)
    hv.node_cmd("kill", "bob")
    hv.hexec(f"CAIRNPORT_JAVA_OPTS=-Dcairnport.maxPayoutFee={low_cap} bash /opt/haveno/haveno-stack.sh start bob daemon 6666 10000 38092")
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
        print({"a": part_a, "b": part_b}[p]())
