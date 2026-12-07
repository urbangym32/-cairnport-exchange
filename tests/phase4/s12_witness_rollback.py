"""Scenario 12 (patch 0014): the seller's data directory AND its guard anchor are restored together from an
old backup mid-trade, so every local copy agrees and local checks cannot see the rollback. With the external
witness configured (docker/compose.testnet.yml), the guard must detect it, refuse to sign, and continue only
after operator recovery (escrow proven unspent, witness records merged). Exactly one payout must result."""
import flow
import hv
from s5_backup import BK, guard, payouts_on_chain, start, stop

pb = hv.pb
CASE = "s12-witness-full-rollback"


def main():
    opts = hv.hexec("echo $CAIRNPORT_JAVA_OPTS; pgrep -af '[a]ppDataDir=/home/vey/haveno/bob ' | grep -o 'cairnport.witnessUrl=[^ ]*'")
    hv.log(CASE, "seller daemon runs with the external witness", "cairnport.witnessUrl=" in opts, opts.strip())
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid = flow.take_offer(alice, flow.post_offer(bob, float(hv.os.environ.get("S12_AMOUNT", "6.59"))).id).trade_id  # run1 6.53 (aborted: witness could not write), run3 6.57
    hv.log(CASE, "trade started", True, {"trade": tid})
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    stop("bob")
    hv.hexec(f"mkdir -p {BK} && rm -rf {BK}/bob-w {BK}/bob-w-anchor && cp -a /home/vey/haveno/bob {BK}/bob-w "
             f"&& cp -a /home/vey/haveno/.cairnport-anchor/bob {BK}/bob-w-anchor")
    seq_backup = (hv.safety_state("bob", tid) or {}).get("seq")
    hv.log(CASE, "seller data directory and guard anchor backed up together", True, {"backup_seq": seq_backup})
    start("bob")
    bob = hv.Node("bob")
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=900, mine_each=0)
    hv.wait(lambda: (hv.safety_state("bob", tid) or {}).get("seq", 0) > (seq_backup or 0), "seller guard moved on", timeout=300, every=5)
    hv.log(CASE, "trade advanced after backup", True, guard("bob", tid))
    stop("bob")
    hv.hexec(f"rm -rf /home/vey/haveno/bob /home/vey/haveno/.cairnport-anchor/bob && cp -a {BK}/bob-w /home/vey/haveno/bob "
             f"&& cp -a {BK}/bob-w-anchor /home/vey/haveno/.cairnport-anchor/bob")
    restored = hv.safety_state("bob", tid) or {}
    hv.log(CASE, "data directory and anchor restored (local copies agree)", restored.get("seq") == seq_backup,
           {"seq": restored.get("seq"), "backup_seq": seq_backup})
    start("bob")
    bob = hv.Node("bob")
    try:
        hv.wait(lambda: guard("bob", tid).get("recoveryRequired"), "guard loaded with recovery required", timeout=600, every=10)
    except TimeoutError:
        pass
    g = guard("bob", tid)
    hv.log(CASE, "guard detects the rollback through the witness and requires recovery",
           bool(g["recoveryRequired"]) and "external witness" in (g.get("recoveryReason") or ""), g)
    try:
        hv.wait(lambda: bob.trade(tid).is_payment_sent, "restored seller re-learns payment sent", timeout=900, every=6)
    except TimeoutError:
        pass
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
    hv.log(CASE, "restored seller refuses to sign; no payout while recovery is required", not published,
           {"payout_published": published, "rpc_error": (err or "")[:300], "guard": guard("bob", tid)})
    hv.hexec(f"mkdir -p /home/vey/haveno/bob/cairnport/recover && echo 'phase4 test: full rollback, operator checked escrow' > /home/vey/haveno/bob/cairnport/recover/{tid}")
    stop("bob")
    start("bob")
    bob = hv.Node("bob")
    err = None
    for _ in range(10):
        try:
            bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=600)
            err = None
            break
        except hv.grpc.RpcError as e:
            err = e.details()
            hv.time.sleep(30)
    g = guard("bob", tid)
    applied = not g["recoveryRequired"] and any("external witness records merged" in e for e in g["events"])
    hv.log(CASE, "recovery applied after escrow proven unspent, witness records merged", applied, g | {"confirm_error": (err or "")[:300]})
    if not applied:
        return tid
    try:
        t = flow.until(alice, tid, "is_payout_published", "payout after recovery", timeout=1500)
    except TimeoutError as e:
        hv.log(CASE, "payout after recovery", False, str(e)[:300])
        return tid
    flow.payout_check(CASE, t)
    hashes = payouts_on_chain(tid, flow.nodes())
    hv.log(CASE, "exactly one payout tx after recovery", len(hashes) == 1, sorted(hashes))
    return tid


if __name__ == "__main__":
    print(main())
