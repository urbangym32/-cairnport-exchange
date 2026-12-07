"""Scenario 14 (patch 0018): a reorganisation deeper than wallet2's 100-block limit while Haveno runs.
Runs 4-6 of the wallet-layer test stopped the Haveno main wallets until an operator moved their caches
aside. Here a trade has unlocked deposits (below the fork), then review_fixes.py deepreorg detaches 300
blocks. Haveno must rescan and reopen its main and trade wallets itself, and the trade must then complete
with the agreed amounts. No manual step is taken on the Haveno side."""
import os
import subprocess
import sys

import flow
import hv

pb = hv.pb
CASE = "s14-deep-reorg-auto-rescan"


def logs(node, pattern, f="{node}.out"):
    return hv.hexec(f"grep -c '{pattern}' /home/vey/haveno/{f.format(node=node)} || true").strip()


def main():
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    # final0019b could not take a new offer (seller funds reserved by leftover offers); reuse the trade that
    # final0019 had already funded when given on the command line
    tid = sys.argv[1] if len(sys.argv) > 1 else flow.take_offer(alice, flow.post_offer(bob, 6.75).id).trade_id
    flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    hv.log(CASE, "trade funded and deposits unlocked before the reorg", True, {"trade": tid})
    before = {k: logs(k, "rescanned and reopened after a deep reorganisation") for k in ("alice", "bob", "arbitrator")}
    env = dict(os.environ, DEEPREORG_HOLD_SECS="420", RUN_ID="s14" + "".join(c for c in hv.RUN if c.isalnum())[-24:])  # review_fixes needs [A-Za-z0-9_]{1,32} (run final0019 failed on this; kept)
    r = subprocess.run([sys.executable, "-I", os.path.join(hv.REPO, "tests", "review_fixes.py"), "deepreorg"],
                       env=env, capture_output=True, text=True, timeout=10800)
    tail = (r.stdout + r.stderr).strip().splitlines()[-8:]
    hv.log(CASE, "300-block reorganisation run (review_fixes deepreorg)", r.returncode == 0, tail)
    hv.mine(2)

    def recovered():
        got = {k: int(logs(k, "rescanned and reopened after a deep reorganisation")) - int(before[k]) for k in ("alice", "bob", "arbitrator")}
        return got if all(v >= 1 for v in got.values()) else None
    try:
        got = hv.wait(recovered, "Haveno wallets rescanned themselves", timeout=2400, every=20, mine_each=1)
        hv.log(CASE, "every Haveno node rescanned and reopened its wallets without an operator", True, got)
    except TimeoutError as e:
        hv.log(CASE, "every Haveno node rescanned and reopened its wallets without an operator", False,
               {k: logs(k, "deep reorganisation") for k in ("alice", "bob", "arbitrator")}, note=str(e)[:200])
    # final0021 read this from <node>.out and got 0 (FAIL kept): wallet2's refusal is only in the wallet-rpc log
    refused = {k: logs(k, "reorg exceeds maximum allowed depth", "{node}/monero-wallet-rpc.log") for k in ("alice", "bob", "arbitrator")}
    hv.log(CASE, "wallets had refused the reorg (so the rescan was needed)", all(int(v) > 0 for v in refused.values()), refused)
    try:
        bal = {k: hv.Node(k).balances().balance for k in ("alice", "bob")}
        hv.log(CASE, "main wallets answer after the rescan", True, bal)
    except Exception as e:
        hv.log(CASE, "main wallets answer after the rescan", False, str(e)[:300])
    try:
        # final0021: ConfirmPaymentReceived hit the 600 s gRPC deadline right after the rescans (FAIL kept); allow longer
        alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid), timeout=600)
        flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=1800, mine_each=0)
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=1500)
        t = flow.until(alice, tid, "is_payout_published", "payout after the deep reorg", timeout=2400)
        hv.log(CASE, "trade completes after the deep reorg", True, flow.summary(t))
        flow.payout_check(CASE, t)
    except Exception as e:
        hv.log(CASE, "trade completes after the deep reorg", False, str(e)[:300])
    for k in ("alice", "bob"):
        g = hv.safety_state(k, tid) or {}
        hv.log(CASE, f"{k} guard after the reorg", None, {"suspended": g.get("settlementSuspended"), "recovery": g.get("recoveryRequired"),
                                                          "events": [e for e in g.get("events", []) if "REORG" in e or "resum" in e][-4:]})
    return tid


if __name__ == "__main__":
    print(main())
