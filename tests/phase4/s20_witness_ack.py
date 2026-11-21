"""Scenario 20 (review of b09c8df, Haveno 0034): the s8b restart failure and the external witness acknowledgement.

Cause found in s8b: the seller's guard saves the witness acknowledgement with its NEXT local save (one save late).
When the node then saves locally without the witness (witness unreachable at a restart, or a restart without
-Dcairnport.witnessUrl as the old s8b harness did), the copy no longer recognises the state the witness holds
(it was its own) and stops with RECOVERY REQUIRED. 0034 records every state it may offer the witness in the same
local write, and accepts the witness only when it holds exactly one of those states (same seq and digest).

Cases (python3 s20_witness_ack.py <case> <amount>):
  unreachable          witness down across a seller restart, then back (the reproduction; FAIL on 0033)
  halt <stage>         seller crashes at <stage> while confirming payment received, then restarts normally:
                       witness-before-put, witness-accepted (before the acknowledgement exists), ack-saved
                       (just after the acknowledgement was saved)
  refused              over-cap payout refused (witness kept), seller killed, restarted with the normal cap
  nowitness            seller restarted WITHOUT the witness setting on a witnessed trade: must refuse to sign;
                       restarted with it: resumes
  makerpolicy          0036 (review R2/P2): the maker (bob) has an open offer and is restarted WITHOUT the witness
                       setting: its offer is not republished and a take is refused before any deposit; restarted
                       with it: the offer is cancelled cleanly
  backup               crash at witness-accepted, data directory + anchor backed up, trade completes, then the
                       backup is restored: must stay blocked (no second payout)
"""
import sys

import flow
import hv
from s5_backup import BK, guard, payouts_on_chain, start, stop

pb = hv.pb
WITNESS = "cairnport-vey-testnet-witness-1"
ARM = "/tmp/cairnport-halt-arm"
BOB_SPEC = "bob daemon 6666 10000 38092"


def trade(case, amount):
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid = flow.take_offer(alice, flow.post_offer(bob, amount).id).trade_id
    hv.log(case, "trade started", True, {"trade": tid, "amount": amount})
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    return tid


def payment_sent(case, tid):
    alice = hv.Node("alice")
    for i in range(6):
        try:
            alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
            break
        except hv.grpc.RpcError as e:
            if "already" in (e.details() or "") or i == 5:
                break
            hv.time.sleep(20)
    flow.until(hv.Node("bob"), tid, "is_payment_sent", "seller sees payment sent", timeout=900, mine_each=0)


def confirm_received(tid, tries=10):
    err = None
    for _ in range(tries):
        try:
            hv.Node("bob").call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600)
            return None
        except hv.grpc.RpcError as e:
            err = e.details()
            if "already" in (err or "").lower():
                return None
            hv.time.sleep(30)
    return err


def bob_alive():
    return bool(hv.hexec("pgrep -f '[a]ppDataDir=/home/vey/haveno/bob ' || true").strip())


def settle(case, tid, expect_events=None):
    """Seller confirms after the restart; exactly one payout; guard never in recovery."""
    g0 = hv.safety_state("bob", tid) or {}
    hv.log(case, "seller guard after restart: no recovery required", not g0.get("recoveryRequired"),
           {"seq": g0.get("seq"), "witnessAcked": g0.get("witnessAcked"), "recoveryReason": g0.get("recoveryReason"),
            "events": (g0.get("events") or [])[-4:]})
    if g0.get("recoveryRequired"):
        return
    err = confirm_received(tid)
    try:
        t = flow.until(hv.Node("alice"), tid, "is_payout_published", "payout after restart", timeout=1500)
    except TimeoutError as e:
        hv.log(case, "payout after restart", False, {"error": str(e)[:200], "confirm_error": (err or "")[:300], "guard": guard("bob", tid)})
        return
    flow.payout_check(case, t)
    hashes = payouts_on_chain(tid, flow.nodes())
    g = hv.safety_state("bob", tid) or {}
    hv.log(case, "exactly one payout; seller guard not in recovery", len(hashes) == 1 and not g.get("recoveryRequired"),
           {"payouts": sorted(hashes), "seq": g.get("seq"), "witnessAcked": g.get("witnessAcked"), "events": (g.get("events") or [])[-4:]})
    return hashes


def witness_entry(tid):
    out = hv.sh(f"docker exec {WITNESS} sh -c 'cat /data/bob/{tid}.json 2>/dev/null || true'")
    return hv.json.loads(out) if out.strip() else {}


def case_unreachable(amount):
    case = "s20-witness-unreachable-restart"
    tid = trade(case, amount)
    payment_sent(case, tid)
    before = hv.safety_state("bob", tid) or {}
    hv.sh(f"docker stop {WITNESS}")
    stop("bob")
    start("bob")
    hv.wait(lambda: (hv.safety_state("bob", tid) or {}).get("seq", 0) > before.get("seq", 0), "seller guard saved locally while the witness is down", timeout=600, every=5)
    err = None
    try:
        hv.Node("bob").call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=300)
    except hv.grpc.RpcError as e:
        err = e.details()
    pub = hv.Node("alice").trade(tid).is_payout_published
    hv.log(case, "witness down: seller refuses to sign (current state cannot be established)", err is not None and not pub,
           {"rpc_error": (err or "")[:300], "payout_published": pub})
    mid = hv.safety_state("bob", tid) or {}
    stop("bob")
    hv.sh(f"docker start {WITNESS}")
    hv.wait(lambda: hv.sh(f"docker inspect -f '{{{{.State.Running}}}}' {WITNESS}").strip() == "true", "witness running", timeout=120)
    hv.time.sleep(5)
    w = witness_entry(tid)
    hv.log(case, "state before the restart with the witness back", True,
           {"local_seq": mid.get("seq"), "saved_ack": mid.get("witnessAcked"), "witness_seq": w.get("seq"),
            "offered": [o.get("seq") for o in mid.get("witnessOffered") or []]})
    start("bob")
    hv.time.sleep(20)
    settle(case, tid)


def case_halt(stage, amount):
    case = f"s20-crash-{stage}"
    tid = trade(case, amount)
    stop("bob")
    hv.hexec(f"rm -f {ARM}")
    hv.node_cmd("start", "bob", f"-Dcairnport.test.haltAt={stage} -Dcairnport.test.haltArmFile={ARM}")
    hv.Node("bob").ready(timeout=900)
    payment_sent(case, tid)
    hv.hexec(f"touch {ARM}")
    try:
        hv.Node("bob").call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=300)
    except hv.grpc.RpcError:
        pass
    try:
        hv.wait(lambda: not bob_alive(), f"seller halts at {stage}", timeout=600, every=3)
        halted = "CAIRNPORT-TEST-HALT " + stage in hv.hexec("grep -h CAIRNPORT-TEST-HALT /home/vey/haveno/bob.out || true")
    except TimeoutError:
        halted = False
    st = hv.safety_state("bob", tid) or {}
    w = witness_entry(tid)
    hv.log(case, f"seller crashed at {stage}", halted,
           {"local_seq": st.get("seq"), "saved_ack": st.get("witnessAcked"), "witness_seq": w.get("seq"),
            "offered": [o.get("seq") for o in st.get("witnessOffered") or []], "payouts": len(st.get("payouts") or [])})
    hv.node_cmd("kill", "bob")
    hv.hexec(f"rm -f {ARM}")
    start("bob")
    hv.time.sleep(20)
    settle(case, tid)
    return tid


def case_refused(amount, low_cap=1_000_000_000):
    case = "s20-overcap-refused-then-crash"
    tid = trade(case, amount)
    stop("bob")
    hv.node_cmd("start", "bob", f"-Dcairnport.maxPayoutFee={low_cap}")  # appended: the witness setting stays
    hv.Node("bob").ready(timeout=900)
    payment_sent(case, tid)
    err = None
    try:
        hv.Node("bob").call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600)
    except hv.grpc.RpcError as e:
        err = e.details()
    try:
        hv.wait(lambda: hv.Node("alice").trade(tid).is_payout_published, "payout (must not happen)", timeout=120, every=8, mine_each=1)
        pub = True
    except TimeoutError:
        pub = False
    log = hv.hexec("grep -h 'exceeds the cap' /home/vey/haveno/bob.out | tail -1 | cut -c1-300 || true")
    hv.log(case, "over-cap payout refused, nothing published", not pub and "exceeds the cap" in ((err or "") + log),
           {"rpc_error": (err or "")[:300], "log": log.strip(), "published": pub})
    hv.node_cmd("kill", "bob")
    hv.log(case, "seller killed after the refusal", not bob_alive(), guard("bob", tid))
    start("bob")
    hv.time.sleep(20)
    settle(case, tid)


def case_nowitness(amount):
    case = "s20-restart-without-witness-setting"
    tid = trade(case, amount)
    payment_sent(case, tid)
    stop("bob")
    hv.hexec(f"CAIRNPORT_JAVA_OPTS=-Dcairnport.paymentSentNudgeMinutes=2 bash /opt/haveno/haveno-stack.sh start {BOB_SPEC}")
    hv.Node("bob").ready(timeout=900)
    opts = hv.hexec("pgrep -af '[a]ppDataDir=/home/vey/haveno/bob ' | grep -o 'cairnport.witnessUrl=[^ ]*' || true")
    err = None
    try:
        hv.Node("bob").call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600)
    except hv.grpc.RpcError as e:
        err = e.details()
    try:
        hv.wait(lambda: hv.Node("alice").trade(tid).is_payout_published, "payout (must not happen)", timeout=120, every=8, mine_each=1)
        pub = True
    except TimeoutError:
        pub = False
    log = hv.hexec("grep -h 'protected by the external witness' /home/vey/haveno/bob.out | tail -1 | cut -c1-300 || true")
    hv.log(case, "witnessed trade, seller without witness setting: refuses to sign, nothing published",
           not opts.strip() and not pub and "protected by the external witness" in ((err or "") + log),
           {"witness_opt": opts.strip(), "rpc_error": (err or "")[:300], "log": log.strip(), "published": pub})
    stop("bob")
    start("bob")
    hv.time.sleep(20)
    settle(case, tid)


def case_backup(amount):
    case = "s20-backup-after-crash-stays-blocked"
    tid = trade(case, amount)
    stop("bob")
    hv.hexec(f"rm -f {ARM}")
    hv.node_cmd("start", "bob", f"-Dcairnport.test.haltAt=witness-accepted -Dcairnport.test.haltArmFile={ARM}")
    hv.Node("bob").ready(timeout=900)
    payment_sent(case, tid)
    hv.hexec(f"touch {ARM}")
    try:
        hv.Node("bob").call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=300)
    except hv.grpc.RpcError:
        pass
    hv.wait(lambda: not bob_alive(), "seller halts at witness-accepted", timeout=600, every=3)
    hv.node_cmd("kill", "bob")
    hv.hexec(f"rm -f {ARM}; mkdir -p {BK} && rm -rf {BK}/bob-s20 {BK}/bob-s20-anchor && cp -a /home/vey/haveno/bob {BK}/bob-s20 "
             f"&& cp -a /home/vey/haveno/.cairnport-anchor/bob {BK}/bob-s20-anchor")
    bk = hv.safety_state("bob", tid) or {}
    hv.log(case, "backup taken right after the crash (holds unacknowledged witness states)", True,
           {"seq": bk.get("seq"), "saved_ack": bk.get("witnessAcked"), "offered": [o.get("seq") for o in bk.get("witnessOffered") or []],
            "witness_seq": witness_entry(tid).get("seq")})
    start("bob")
    hv.time.sleep(20)
    hashes = settle(case, tid)
    hv.wait(lambda: (witness_entry(tid).get("seq") or 0) > max([o.get("seq", 0) for o in bk.get("witnessOffered") or []] + [bk.get("seq", 0)]),
            "witness moved past every state in the backup", timeout=900, every=10, mine_each=1)
    stop("bob")
    hv.hexec(f"rm -rf {BK}/bob-s20-live {BK}/bob-s20-live-anchor && cp -a /home/vey/haveno/bob {BK}/bob-s20-live "
             f"&& cp -a /home/vey/haveno/.cairnport-anchor/bob {BK}/bob-s20-live-anchor")
    hv.hexec(f"rm -rf /home/vey/haveno/bob /home/vey/haveno/.cairnport-anchor/bob && cp -a {BK}/bob-s20 /home/vey/haveno/bob "
             f"&& cp -a {BK}/bob-s20-anchor /home/vey/haveno/.cairnport-anchor/bob")
    start("bob")
    try:
        hv.wait(lambda: (hv.safety_state("bob", tid) or {}).get("recoveryRequired"), "restored copy blocked", timeout=600, every=10)
    except TimeoutError:
        pass
    g = hv.safety_state("bob", tid) or {}
    hv.log(case, "restored backup is blocked by the witness (recovery required)",
           bool(g.get("recoveryRequired")) and "external witness" in (g.get("recoveryReason") or ""),
           {"seq": g.get("seq"), "witness_seq": witness_entry(tid).get("seq"), "reason": g.get("recoveryReason")})
    err = None
    try:
        hv.Node("bob").call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=300)
    except hv.grpc.RpcError as e:
        err = e.details()
    hv.mine(3)
    after = payouts_on_chain(tid, flow.nodes())
    hv.log(case, "restored copy signs nothing new; still exactly one payout", after == (hashes or set()) and len(after) == 1,
           {"payouts": sorted(after), "rpc_error": (err or "")[:300]})
    # put the live copy back so later scenarios run against the current state
    stop("bob")
    hv.hexec(f"rm -rf /home/vey/haveno/bob /home/vey/haveno/.cairnport-anchor/bob && cp -a {BK}/bob-s20-live /home/vey/haveno/bob "
             f"&& cp -a {BK}/bob-s20-live-anchor /home/vey/haveno/.cairnport-anchor/bob")
    start("bob")


def case_makerpolicy(amount):
    case = "s20-maker-without-witness-setting"
    n = flow.nodes()
    alice = n["alice"]
    oid = flow.post_offer(n["bob"], amount).id
    hv.log(case, "offer posted by bob with the witness configured", True, {"offer": oid, "amount": amount})
    stop("bob")
    hv.hexec(f"CAIRNPORT_JAVA_OPTS=-Dcairnport.paymentSentNudgeMinutes=2 bash /opt/haveno/haveno-stack.sh start {BOB_SPEC}")
    hv.Node("bob").ready(timeout=900)
    opts = hv.hexec("pgrep -af '[a]ppDataDir=/home/vey/haveno/bob ' | grep -o 'cairnport.witnessUrl=[^ ]*' || true")
    hv.time.sleep(60)
    log = hv.hexec("grep -h 'open offers not published' /home/vey/haveno/bob.out | tail -1 | cut -c1-300 || true")
    err, tid = None, None
    try:
        r = alice.call("trades", "TakeOffer", pb.TakeOfferRequest(offer_id=oid, payment_account_id=flow.accounts()["alice"],
                       approved_max_deposit_fee=flow.default_approval(alice, amount)), timeout=600, retries=1)
        tid = r.trade.trade_id if r.HasField("trade") else None
        err = r.failure_reason.description if r.HasField("failure_reason") else None
    except hv.grpc.RpcError as e:
        err = e.details()
    bob_trades = [t.trade_id for t in hv.Node("bob").call("trades", "GetTrades", pb.GetTradesRequest()).trades]
    hv.log(case, "maker without the witness setting: offer not republished, take refused, no trade on the maker",
           not opts.strip() and "open offers not published" in log and oid not in bob_trades and (tid is None or err),
           {"witness_opt": opts.strip(), "log": log.strip(), "take_error": (err or "")[:300], "taken_trade": tid, "maker_has_trade": oid in bob_trades})
    stop("bob")
    start("bob")
    try:
        hv.Node("bob").call("offers", "CancelOffer", pb.CancelOfferRequest(id=oid), timeout=300)
        cancelled = True
    except hv.grpc.RpcError as e:
        cancelled = e.details()
    hv.log(case, "restarted with the witness: the offer is cancelled cleanly", cancelled is True, {"cancel": cancelled})


def main():
    case, rest = sys.argv[1], sys.argv[2:]
    if case == "halt":
        case_halt(rest[0], float(rest[1]))
    else:
        {"unreachable": case_unreachable, "refused": case_refused, "nowitness": case_nowitness, "makerpolicy": case_makerpolicy, "backup": case_backup}[case](float(rest[0]))


if __name__ == "__main__":
    main()
