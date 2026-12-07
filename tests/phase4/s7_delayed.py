"""Scenario 7: delayed / uncertain transactions.
 A. Haveno's daemon stops responding (container paused) while the seller signs and submits the
    payout. The submit outcome is unknown: the payout must stay live (kept for re-broadcast), nothing
    is released, no second payout is authorised. After the daemon returns, the same payout settles.
 B. The payout reaches the pool but is not mined for many minutes (no blocks). The trade must keep
    waiting on the same payout, not fail or create another."""
import threading
import time

import chain
import flow
import hv
import vey

pb = hv.pb
NODE_A = "cairnport-vey-testnet-vey-node-a-1"


def payouts(name, tid):
    return [{x: p.get(x) for x in ("kind", "role", "status", "txHash")} for p in (hv.safety_state(name, tid) or {}).get("payouts", [])]


def guard(name, tid):
    st = hv.safety_state(name, tid) or {}
    return {k: st.get(k) for k in ("lastSubmit", "lastSubmitDetail")} | {"payouts": payouts(name, tid), "events": st.get("events", [])[-4:]}


def part_a(pause_secs=150):
    case = "s7a-daemon-unresponsive-at-submit"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid = flow.take_offer(alice, flow.post_offer(bob, 6.5).id).trade_id
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=900, mine_each=0)
    before = {k: int(n[k].balances().balance) for k in ("alice", "bob")}
    hv.sh(f"docker pause {NODE_A}")
    hv.log(case, "node A (Haveno's daemon) paused", True, {"seconds": pause_secs})
    res = {}

    def confirm():
        try:
            bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=pause_secs + 400, retries=1)
            res["rpc"] = "ok"
        except hv.grpc.RpcError as e:
            res["rpc"] = e.details()[:300]
    th = threading.Thread(target=confirm)
    th.start()
    time.sleep(pause_secs)
    during = {"bob": guard("bob", tid)}
    hv.sh(f"docker unpause {NODE_A}")
    hv.log(case, "guard state while the daemon was unresponsive", None, during)
    th.join(timeout=600)
    hv.log(case, "seller confirm call result", None, res)
    released_early = any(p.get("status") in ("REJECTED_PERMANENTLY",) for p in payouts("bob", tid))
    hv.log(case, "an unknown submit outcome is not treated as a permanent rejection", not released_early, payouts("bob", tid))
    try:
        t = flow.until(alice, tid, "is_payout_published", "payout after daemon returns", timeout=1500)
    except TimeoutError:
        try:
            bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600, retries=1)
        except hv.grpc.RpcError as e:
            hv.log(case, "seller retry after daemon returns", None, e.details()[:300])
        t = flow.until(alice, tid, "is_payout_published", "payout after retry", timeout=1500)
    flow.payout_check(case, t)
    hashes = {p["txHash"] for k in ("alice", "bob") for p in payouts(k, tid) if p.get("txHash")} | {t.payout_tx_id}
    hv.log(case, "exactly one payout tx for the escrow", len(hashes) == 1, sorted(hashes))
    hv.log(case, "seller guard after settlement", None, guard("bob", tid))
    return tid


def part_b(wait_secs=600):
    case = "s7b-payout-unmined"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid = flow.take_offer(alice, flow.post_offer(bob, 6.6).id).trade_id
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=900, mine_each=0)
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
    t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900, mine_each=0)
    pay = t.payout_tx_id
    h0 = vey.height()
    hv.log(case, "payout in pool; no blocks will be mined", True, {"payout": pay, "where": chain.tx_where(pay), "height": h0})
    time.sleep(wait_secs)
    t = bob.trade(tid)
    hv.log(case, f"after {wait_secs}s unmined: same payout, trade not failed", t.payout_tx_id == pay and t.is_payout_published and vey.height() == h0,
           {"where": chain.tx_where(pay), "summary": flow.summary(t), "guard": guard("bob", tid)})
    hv.wait(lambda: isinstance(chain.tx_where(pay), int), "payout mined", timeout=600, every=3, mine_each=1)
    t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1500)
    flow.payout_check(case, t)
    hv.log(case, "delayed payout settles unchanged", t.payout_tx_id == pay, {"payout": pay, "height": chain.tx_where(pay)})
    return tid


def restart_bob(opts=""):
    hv.node_cmd("stop", "bob")
    time.sleep(20)
    hv.node_cmd("kill", "bob")
    # final0036 FAIL kept: replacing CAIRNPORT_JAVA_OPTS dropped the witness setting, and since 0035 such a node refuses
    # to offer (node policy). node_cmd appends to the container's options instead.
    hv.node_cmd("start", "bob", opts)
    hv.Node("bob").ready(timeout=900)
    return hv.Node("bob")


def part_c(kind="timeout", n=2):
    """C. The seller's payout submit fails n times with an error of the given class (test hook
    -Dcairnport.test.submitFault, thrown just before the daemon call). An uncertain or temporary failure
    must keep the signed payout and re-broadcast the SAME tx; nothing is re-signed or released."""
    case = f"s7c-submit-{kind}-x{n}"
    n_ = flow.nodes()
    alice = n_["alice"]
    bob = restart_bob(f"-Dcairnport.test.submitFault={kind}:{n}")
    tid = flow.take_offer(alice, flow.post_offer(bob, 6.9 if kind == "timeout" else 6.95).id).trade_id
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=900, mine_each=0)
    try:
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=900, retries=1)
        rpc = "ok"
    except hv.grpc.RpcError as e:
        rpc = e.details()[:300]
    hv.log(case, "seller confirm call result", None, rpc)
    g = guard("bob", tid)
    log = hv.hexec("grep -h 'classified' /home/vey/haveno/bob.out | tail -4 | cut -c1-260 || true").strip()
    hv.log(case, f"{n} submit failures classified, payout kept (not released, not re-signed)",
           all(p.get("status") != "REJECTED_PERMANENTLY" for p in g["payouts"]) and sum(1 for p in g["payouts"] if p.get("role") == "SIGNED") == 1,
           {"guard": g, "log": log[-600:]})
    t = flow.until(alice, tid, "is_payout_published", "same payout published by retry", timeout=1500)
    hashes = {p["txHash"] for k in ("alice", "bob") for p in payouts(k, tid) if p.get("txHash")} | {t.payout_tx_id}
    hv.log(case, "exactly one payout tx; retries re-broadcast the same signed tx", len(hashes) == 1, sorted(hashes))
    flow.payout_check(case, t)
    restart_bob()
    return tid


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:] or ["a", "b"]:
        print({"a": part_a, "b": part_b, "c": part_c, "ct": lambda: part_c("temporary", 2)}[p]())
