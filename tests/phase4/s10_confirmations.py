"""Scenario 10: confirmation threshold in a live trade.
 A. A 150 VEY trade needs more than Haveno's usual 10 confirmations: the stored requirement follows the
    formula, and the deposits are not treated as unlocked before every deposit has that many.
 C. As A with a trade large enough to need more than Haveno's 30-block finalization depth (Codex review of
    PR 2: finalization used the fixed 30, and a finalized trade counts as unlocked).
 B. With a test cap below that requirement, the seller's offer is refused at posting (no funds are
    reserved), instead of creating a trade that could never unlock."""
import math
import time

import chain
import flow
import hv
import vey

pb = hv.pb


def confs(tx):
    h = chain.tx_where(tx)
    return vey.height() - h if isinstance(h, int) else 0


def part_a(amount=150, case="s10a-threshold-above-10", above=10):
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid = flow.take_offer(alice, flow.post_offer(bob, amount).id).trade_id
    t = flow.until(alice, tid, "is_deposits_published", "deposits published", timeout=900, mine_each=0)
    deps = [t.maker_deposit_tx_id, t.taker_deposit_tx_id]
    seen = []
    deadline = time.time() + 3600
    while time.time() < deadline:
        t = alice.trade(tid)
        st = hv.safety_state("alice", tid) or {}
        c = min(confs(d) for d in deps)
        seen.append((c, t.is_deposits_unlocked))
        if t.is_deposits_unlocked:
            break
        hv.mine(1)
        time.sleep(25)  # Haveno polls the daemon every 20 s
    req = st.get("requiredConfirmations")
    escrow, reward = int(st.get("escrowAmount") or 0), int(st.get("blockRewardAtCalc") or 1)
    expect = max(10, math.ceil(2 * escrow / reward))
    hv.log(case, f"stored requirement matches max(10, ceil(2 x escrow / reward)) and exceeds {above}", req == expect and req > above,
           {"required": req, "escrow_vey": escrow / hv.ATOMIC, "reward_vey": reward / hv.ATOMIC}, expect)
    early = [c for c, u in seen if u and c < (req or 0)]
    hv.log(case, "deposits not treated as unlocked before the threshold", not early and seen[-1][1],
           {"(confirmations, unlocked) samples": seen[-6:], "required": req})
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment", timeout=900, mine_each=0)
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
    t = flow.until(alice, tid, "is_payout_published", "payout", timeout=1200)
    flow.payout_check(case, t)
    return tid


def part_c():
    return part_a(amount=480, case="s10c-threshold-above-finalization-30", above=30)


def part_b(amount=150, cap=11):
    case = "s10b-offer-refused-above-cap"
    hv.node_cmd("stop", "bob"); time.sleep(20); hv.node_cmd("kill", "bob")
    hv.hexec(f"CAIRNPORT_JAVA_OPTS=-Dcairnport.maxConfirmations={cap} bash /opt/haveno/haveno-stack.sh start bob daemon 6666 10000 38092")
    hv.Node("bob").ready(timeout=900)
    bob = hv.Node("bob")
    hv.wait(lambda: int(bob.balances().available_balance) > 0, "seller wallet synced", timeout=600, every=6)
    reserved0 = int(bob.balances().reserved_offer_balance)
    try:
        o = flow._post(bob, flow.accounts()["bob"], amount, 0.15)
        hv.log(case, f"offer needing more than {cap} confirmations is refused", False, {"posted": o.id})
    except hv.grpc.RpcError as e:
        hv.log(case, f"offer needing more than {cap} confirmations is refused", "cap" in (e.details() or ""), e.details()[:300])
    hv.log(case, "no funds reserved by the refused offer", int(bob.balances().reserved_offer_balance) == reserved0,
           int(bob.balances().reserved_offer_balance) / hv.ATOMIC)
    small = flow._post(bob, flow.accounts()["bob"], 5, 0.15)
    hv.log(case, "a small offer under the same cap is accepted", True, small.id)
    bob.call("offers", "CancelOffer", pb.CancelOfferRequest(id=small.id))
    hv.node_cmd("stop", "bob"); time.sleep(20); hv.node_cmd("kill", "bob")
    hv.node_cmd("start", "bob")
    hv.Node("bob").ready(timeout=900)


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:] or ["b", "a"]:
        print({"a": part_a, "b": part_b, "c": part_c}[p]())
