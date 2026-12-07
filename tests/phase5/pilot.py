"""Phase 5 pilot trades 2-50 on the isolated FCMP++ QA testnet (loopback only). Each trade uses a distinct amount
(Haveno refuses a second open trade with the same amount). Every deposit and payout must be FCMP++ in the transaction
data; any older-format transaction stops the run (FORMAT_STOP).

Kinds:
  clean          seller confirms, seller proposes the payout, buyer co-signs, seller completes and submits
  arb-cosign     buyer is offline when the seller confirms: the arbitrator co-signs instead
  dispute-buyer  seller disputes after payment sent; arbitrator (proposer) rules for the buyer
  dispute-seller same, ruling for the seller
  timeout        seller goes offline after the buyer sends payment; buyer disputes; arbitrator rules for the buyer
  one-sided-s    only the seller's deposit reaches the chain; seller refunded by dispute (test hook relayOnlyDeposit)
  one-sided-b    only the buyer's deposit reaches the chain; buyer refunded by dispute

Usage: python3 pilot.py FIRST LAST     (trade numbers, 2..50; the schedule below fixes each trade's kind)"""
import os
import sys
import time

import p5

hv, pb, flow = p5.hv, p5.pb, p5.flow

SPECIAL = {5: "dispute-buyer", 9: "arb-cosign", 12: "dispute-seller", 16: "timeout", 20: "dispute-buyer",
           24: "arb-cosign", 28: "dispute-seller", 32: "timeout", 36: "dispute-buyer", 40: "arb-cosign",
           44: "dispute-seller", 48: "one-sided-s", 49: "one-sided-b"}


def kind_of(n):
    return SPECIAL.get(n, "clean")


def amount_of(n):
    # distinct per trade, 2.2-10.5 VEY; P5_AMOUNT_OFFSET moves a rerun off an amount still held by an open trade
    # (trade 48's first try stays open in dispute, so its rerun needs another amount)
    return round(2 + n * 0.17 + 0.003 * n + float(os.environ.get("P5_AMOUNT_OFFSET", "0")), 3)


def fmt(case, what, txid, node=None, tid=None):
    if not txid and node is not None:  # the payout id can be empty for a moment right after publishing
        txid = hv.wait(lambda: node.trade(tid).payout_tx_id, "payout tx id", timeout=300, every=5)
    facts = p5.fcmp_facts(txid)
    ok = p5.is_fcmp(facts)
    hv.log(case, f"{what} {txid[:16]}… is FCMP++ in the transaction data", ok, facts)
    if not ok:
        hv.log(case, "FORMAT_STOP: a trade transaction is not FCMP++; the pilot stops", False, facts)
        sys.exit(2)


def restart(name, opts=""):
    hv.node_cmd("stop", name)
    try:
        hv.wait(lambda: not hv.hexec(f"pgrep -f '[a]ppDataDir=/home/vey/haveno/{name} ' || true").strip(), f"{name} stopped", timeout=600, every=3)
    except TimeoutError:
        pass
    hv.node_cmd("kill", name)
    hv.node_cmd("start", name, opts)
    ready_fresh(name)


def ready_fresh(name, timeout=1800):
    """Wait for a restarted node from a new process: in this process gRPC keeps reusing the broken connection to the
    old server and never sees the restarted node as initialised (trade 9, first run)."""
    import subprocess
    code = (f"import p5,sys; sys.exit(0 if p5.hv.Node({name!r}).call('account','IsAppInitialized',"
            "p5.pb.IsAppInitializedRequest(),timeout=10,retries=1).is_app_initialized else 1)")
    t = time.time()
    while time.time() - t < timeout:
        if subprocess.run([sys.executable, "-c", code], cwd=p5.HERE, capture_output=True, timeout=120).returncode == 0:
            return
        time.sleep(10)
    raise TimeoutError(f"{name} not initialised")


def _ready_from_new_process(self, timeout=1800):
    ready_fresh(self.name, timeout)
    return True


# trade 48, first run: even with its own subchannel pool, a Node made in this process right after a restart never saw the
# arbitrator as initialised; check readiness from a new process everywhere (also inside the Phase 4 helpers)
hv.Node.ready = _ready_from_new_process


def stop(name):
    hv.node_cmd("stop", name)
    hv.wait(lambda: not hv.hexec(f"pgrep -f '[a]ppDataDir=/home/vey/haveno/{name} ' || true").strip(), f"{name} stopped", timeout=600, every=3)


def one_live_allocation(case, tid):
    for k in ("alice", "bob", "arbitrator"):
        st = hv.safety_state(k, tid) or {}
        live = {p.get("allocation") for p in st.get("payouts", []) if p.get("status") in ("LIVE", "SETTLED_ON_CHAIN")}
        hv.log(case, f"{k}: at most one live allocation per escrow", len(live) <= 1, sorted(live))


def confirm_sent(alice, tid, timeout=600):
    """The buyer can confirm only once the seller's payment account details arrived (trade 26: they came a little after
    the deposits unlocked)."""
    t0 = time.time()
    while True:
        try:
            alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
            return
        except hv.grpc.RpcError as e:
            if "payment account details have been received" not in (e.details() or "") or time.time() - t0 > timeout:
                raise
            time.sleep(10)


def confirm_received(bob, tid, timeout=600):
    """The seller's node refuses while it sees its Monero node as offline (trade 38: the loopback test node briefly lost
    its only peer, and Haveno treats a node with no peers as offline)."""
    t0 = time.time()
    while True:
        try:
            bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
            return
        except hv.grpc.RpcError as e:
            if "not connected to a Monero node" not in (e.details() or "") or time.time() - t0 > timeout:
                raise
            time.sleep(15)


def ruling(trade_winner):
    return getattr(hv.pb_pb2.DisputeResult.Winner, trade_winner)


def resolve(arb, case, tid, w):
    hv.wait(lambda: any(d.trade_id == tid for d in arb.call("disputes", "GetDisputes", pb.GetDisputesRequest()).disputes),
            "arbitrator sees dispute", timeout=600, every=6)
    arb.call("disputes", "ResolveDispute", pb.ResolveDisputeRequest(trade_id=tid, winner=ruling(w), reason=hv.pb_pb2.DisputeResult.Reason.OTHER,
                                                                   summary_notes=f"phase5 pilot ruling for {w}"), timeout=900, retries=1)
    hv.log(case, f"arbitrator resolved dispute for the {w.lower()} (arbitrator proposes the FCMP++ payout)", True)


def trade(n):
    kind = kind_of(n)
    case = f"p{n:02d}-{kind}" + os.environ.get("P5_CASE_SUFFIX", "")
    amt = amount_of(n)
    nodes = flow.nodes()
    alice, bob, arb = nodes["alice"], nodes["bob"], nodes["arbitrator"]
    t0 = time.time()
    if kind.startswith("one-sided"):
        import s16_review_9507ffa as s16
        s16.CASE = case
        committed = "seller" if kind == "one-sided-s" else "buyer"
        tid, _o, nn, dropped, _hex, _before = s16.one_sided_refund(case, committed, amt, "")
        t = nn["winner"].trade(tid)
        kept = t.maker_deposit_tx_id if committed == "seller" else t.taker_deposit_tx_id
        fmt(case, f"kept {committed} deposit", kept)
        fmt(case, "refund payout", t.payout_tx_id, nn["winner"], tid)
        hv.log(case, "dropped deposit never reached the chain", p5.fcmp_facts(dropped).get("found") is False if dropped else False, dropped)
        one_live_allocation(case, tid)
        s16.restart_nodes(s16.FLAG_NODES)  # back to normal relaying
        for k in s16.FLAG_NODES:
            hv.Node(k).ready(timeout=1800)
        hv.log(case, "trade done", True, {"trade": tid, "minutes": round((time.time() - t0) / 60, 1)})
        return tid
    offer = flow.post_offer(bob, amt)
    tid = flow.take_offer(alice, offer.id).trade_id
    hv.log(case, "trade started", True, {"trade": tid, "amount": amt})
    t = flow.until(alice, tid, "is_deposits_published", "deposits published", timeout=900)
    fmt(case, "maker deposit", t.maker_deposit_tx_id)
    fmt(case, "taker deposit", t.taker_deposit_tx_id)
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    confirm_sent(alice, tid)
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=600, mine_each=0)
    watcher = alice
    if kind == "clean":
        confirm_received(bob, tid)
        t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
        flow.payout_check(case, t)
        watcher = bob
    elif kind == "arb-cosign":
        stop("alice")
        hv.log(case, "buyer offline before the seller confirms", True)
        confirm_received(bob, tid)
        t = flow.until(bob, tid, "is_payout_published", "payout published with the arbitrator as co-signer", timeout=1500)
        flow.payout_check(case, t)
        restart("alice")
        alice = hv.Node("alice")
        hv.log(case, "buyer back online", True)
        watcher = bob
    elif kind.startswith("dispute"):
        bob.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
        hv.log(case, "seller opened dispute", True)
        w = "BUYER" if kind == "dispute-buyer" else "SELLER"
        resolve(arb, case, tid, w)
        t = flow.until(alice, tid, "is_payout_published", "dispute payout published", timeout=1500)
        s = flow.summary(alice.trade(tid))
        hv.log(case, "payout follows ruling", (s["buyer_payout"] > s["seller_payout"]) == (w == "BUYER"), s)
    elif kind == "timeout":
        stop("bob")
        hv.log(case, "seller offline after the buyer sent payment (never confirms)", True)
        alice.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
        hv.log(case, "buyer opened dispute", True)
        resolve(arb, case, tid, "BUYER")
        t = flow.until(alice, tid, "is_payout_published", "dispute payout published", timeout=1500)
        s = flow.summary(alice.trade(tid))
        hv.log(case, "buyer refunded/paid with the seller offline", s["buyer_payout"] > s["seller_payout"], s)
        restart("bob")
        bob = hv.Node("bob")
        flow.until(bob, tid, "is_payout_published", "seller sees the payout after restart", timeout=900)
        hv.log(case, "seller back online and sees the payout", True)
    t = watcher.trade(tid)
    fmt(case, "payout", t.payout_tx_id, watcher, tid)
    one_live_allocation(case, tid)
    t = flow.until(alice, tid, "is_payout_unlocked", "payout unlocked", timeout=1800)
    hv.log(case, "trade done", True, flow.summary(t) | {"minutes": round((time.time() - t0) / 60, 1)})
    return tid


def main(first, last):
    for n in range(first, last + 1):
        print(f"=== trade {n} ({kind_of(n)}, {amount_of(n)} VEY)", flush=True)
        try:
            trade(n)
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001
            hv.log(f"p{n:02d}-{kind_of(n)}" + os.environ.get("P5_CASE_SUFFIX", ""), "trade raised an error (run stops for inspection)", False, str(e)[:400])
            sys.exit(1)


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
