"""Scenario 4: crashes. kill -9 the seller after deposits publish and the buyer after payment is sent,
restart each, and check the trade completes with one payout and intact guard records (no recovery
demanded, because the anchor and mirror records stay consistent across a crash)."""
import flow
import hv

pb = hv.pb
CASE = "s4-crash"


def restart(name):
    hv.node_cmd("kill", name)
    hv.log(CASE, f"{name} killed with SIGKILL", True)
    hv.time.sleep(5)
    hv.node_cmd("start", name)
    hv.Node(name).ready(timeout=900)
    hv.log(CASE, f"{name} restarted", True)


def main():
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid = flow.take_offer(alice, flow.post_offer(bob, 6.1).id).trade_id
    hv.log(CASE, "trade started", True, {"trade": tid})
    flow.until(alice, tid, "is_deposits_published", "deposits published", timeout=900)
    restart("bob")
    bob = hv.Node("bob")
    st = hv.safety_state("bob", tid) or {}
    hv.log(CASE, "seller guard after crash: no recovery required", not st.get("recoveryRequired"),
           {k: st.get(k) for k in ("recoveryRequired", "recoveryReason", "nonceFresh")})
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=900, mine_each=0)
    restart("alice")
    alice = hv.Node("alice")
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600)
    t = flow.until(bob, tid, "is_payout_published", "payout published after buyer restart", timeout=1500)
    flow.payout_check(CASE, t)
    flow.until(alice, tid, "is_payout_published", "buyer sees payout after restart", timeout=900)
    for k in ("alice", "bob"):
        st = hv.safety_state(k, tid) or {}
        hv.log(CASE, f"{k} guard record after crash", not st.get("recoveryRequired"),
               {"recoveryRequired": st.get("recoveryRequired"), "payouts": [{x: p.get(x) for x in ("kind", "role", "status")} for p in st.get("payouts", [])],
                "events": st.get("events", [])[-6:]})
    hv.log(CASE, "trade completes after two crashes", True, flow.summary(bob.trade(tid)))


if __name__ == "__main__":
    main()
