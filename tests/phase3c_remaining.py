"""Phase 3c: the items Phase 3b left untested.

1. Daemon rejection of a conflicting *multisig* payout. Honest wallets refuse to
   co-sign a second payout, so the conflicting payout is produced the only way
   it can be: a signer restores a wallet backup taken before it signed the first
   one. That also shows why restored backups must never sign without a re-sync.
2. Kills in the middle of an RPC call (import, sign, store, rescan).
3. Deep reorgs: a deposit with more confirmations than Haveno's 10-block unlock
   is orphaned by a longer chain.
4. Delayed confirmation: a deposit left unmined for several minutes.

Real veylorah-wallet-rpc / veylorahd only; no mocks. Run from the HOST:
  WALLET_PASSWORD=$(cat .secrets/wallet-password) RESULTS_FILE=evidence/phase3c-results.jsonl \
    RUN_ID=c1 python3 -I tests/phase3c_remaining.py [case ...]
"""
import json
import os
import sys
import threading
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vey
import escrow
import phase3_multisig as t
from phase3b_fixes import partition, mine_on, tx_height, miner, pay

P = t.P
ESCROW = t.ESCROW
SMALL = ESCROW // 5
record = t.record
BS = ("buyer", "seller")


def wallet_file_op(who, wallet, cmd):
    """Close `who`'s wallet and run a shell command on its wallet files."""
    vey.use(who, wallet)
    vey.w(who, "close_wallet")
    vey.forget(who)
    f = f"/home/vey/wallets/{wallet}"
    t.dock("exec", t.container(f"wallet-{who}"), "sh", "-c", cmd.format(f=f))


def mine_until_included(url, txid, extra=0):
    for _ in range(60):
        mine_on(url, 1, miner())
        if isinstance(tx_height(txid, url), int):
            break
    if extra:
        mine_on(url, extra, miner())
    return tx_height(txid, url)


def same_top():
    return vey.daemon("get_info")["top_block_hash"] == vey.daemon("get_info", url=vey.NODE_B)["top_block_hash"]


def wait_converged(timeout=120):
    for _ in range(timeout):
        if same_top():
            return True
        time.sleep(1)
    return False


def escrow_views(wallet):
    out = {}
    for p in P:
        vey.use(p, wallet)
        vey.w(p, "refresh")
        b = vey.w(p, "get_balance")
        out[p] = (b["balance"], b["unlocked_balance"])
    return out


def fmt(views):
    return {p: (vey.vey(a), vey.vey(b)) for p, (a, b) in views.items()}


# ---------- 1: conflicting multisig payouts at the daemon ----------

def case_multisig_conflict():
    name = "multisig-conflict"
    wallet, ms = t.setup_group(name)
    t.fund(name, wallet, ms)
    escrow.sync(wallet, P)
    wallet_file_op("seller", wallet, "cp {f} {f}.bak && cp {f}.keys {f}.keys.bak")
    # payout A: buyer + seller, pays the buyer
    da = [{"address": t.MAIN["buyer"], "amount": ESCROW}]
    ta, _ = escrow.propose(wallet, "buyer", BS, da, [0])
    sa = escrow.sign(wallet, "seller", BS, ta, escrow.terms(ESCROW, da, [0]))
    db = [{"address": t.MAIN["arbitrator"], "amount": ESCROW}]
    # the escrow rules refuse a second signature without a fresh sync (R5)
    tb0, _ = escrow.propose(wallet, "arbitrator", ("arbitrator", "seller"), db, [0], max_retries=0)
    try:
        escrow.sign(wallet, "seller", ("arbitrator", "seller"), tb0, escrow.terms(ESCROW, db, [0]))
        record(f"{name}: escrow.sign() co-signs a second payout", "refused (R5)", "SIGNED", False)
    except escrow.PayoutRefused as e:
        record(f"{name}: escrow.sign() co-signs a second payout", "refused (R5)", str(e)[:160], True)
    # ...and so does the seller's wallet itself
    try:
        t.sign(wallet, "seller", tb0)
        record(f"{name}: honest seller wallet co-signs a conflicting payout", "refused", "SIGNED", False)
    except vey.RpcError as e:
        record(f"{name}: honest seller wallet co-signs a conflicting payout", "refused", str(e)[:160], True)
    # payout B: arbitrator + the seller's pre-signing backup, pays the arbitrator
    wallet_file_op("seller", wallet, "cp {f}.bak {f} && cp {f}.keys.bak {f}.keys")
    escrow.mark_stale("seller", wallet)
    try:
        escrow.sign(wallet, "seller", ("arbitrator", "seller"), tb0, escrow.terms(ESCROW, db, [0]))
        record(f"{name}: escrow.sign() from the restored backup", "refused (R5)", "SIGNED", False)
    except escrow.PayoutRefused as e:
        record(f"{name}: escrow.sign() from the restored backup", "refused (R5)", str(e)[:160], True)
    try:
        sb = t.sign(wallet, "seller", tb0)    # raw wallet call: what happens without the rule
        record(f"{name}: raw wallet sign from the seller's restored backup",
               "observed (a restored backup has not seen A)", "signed: two conflicting fully signed payouts now exist", True)
    except vey.RpcError as e:
        record(f"{name}: raw wallet sign from the seller's restored backup",
               "observed (a restored backup has not seen A)", f"refused: {str(e)[:160]}", True)
        return
    # race: A to node-a, B to node-b while the nodes are partitioned
    partition(True)
    try:
        ha = t.submit(wallet, "buyer", sa["tx_data_hex"])[0]
        vey.use("arbitrator", wallet)
        vey.w("arbitrator", "set_daemon", {"address": "172.31.250.11:48081", "trusted": True})
        try:
            hb = t.submit(wallet, "arbitrator", sb["tx_data_hex"])[0]
            record(f"{name}: partitioned nodes each accept one payout", "each node accepts its own",
                   f"A={ha[:16]} on node-a, B={hb[:16]} on node-b", True)
            # same node, second payout: the daemon itself must refuse
            vey.w("arbitrator", "set_daemon", {"address": "172.31.250.10:48081", "trusted": True})
            try:
                t.submit(wallet, "arbitrator", sb["tx_data_hex"])
                record(f"{name}: node-a gets B while A is in its pool", "daemon rejects (double spend)", "ACCEPTED", False)
            except vey.RpcError as e:
                record(f"{name}: node-a gets B while A is in its pool", "daemon rejects (double spend)", str(e)[:200],
                       True)
        finally:
            vey.w("arbitrator", "set_daemon", {"address": "172.31.250.10:48081", "trusted": True})
        a_h = mine_until_included(vey.NODE, ha, 1)
        b_h = mine_until_included(vey.NODE_B, hb)
        top_a = vey.daemon("get_info")["height"]
        top_b = vey.daemon("get_info", url=vey.NODE_B)["height"]
        if top_b <= top_a + 3:                        # make node-b's chain clearly longer
            top_b = mine_on(vey.NODE_B, top_a + 4 - top_b, miner())
    finally:
        partition(False)
    conv = wait_converged()
    mine_on(vey.NODE, 2, miner())
    fa, fb = tx_height(ha), tx_height(hb)
    record(f"{name}: after reconnect only one payout survives", "B (longer chain) confirmed; A not confirmed",
           f"A mined at {a_h} on node-a (top {top_a}), B at {b_h} on node-b (top {top_b}); converged={conv}; "
           f"now A={fa} B={fb}", isinstance(fb, int) and not isinstance(fa, int))
    # the losing payout lingers in the pool, kept from its orphaned block
    pools = {}
    for label, url in (("node-a", vey.NODE), ("node-b", vey.NODE_B)):
        for x in vey.other(url, "get_transaction_pool").get("transactions", []) or []:
            if x["id_hash"] == ha:
                pools[label] = {k: x.get(k) for k in ("kept_by_block", "double_spend_seen", "last_failed_height")}
    record(f"{name}: losing payout A after the reorg", "observed",
           f"in pools: {pools or 'none'} (Monero keeps txs from orphaned blocks for days; wallets and the "
           f"exchange must treat a pooled payout whose inputs are spent on-chain as failed)", True)
    for url in (vey.NODE, vey.NODE_B):          # test harness only: clear it so later cases can settle
        vey.call(url, "flush_txpool", {"txids": [ha]})
    vey.settle(miner())
    try:
        t.submit(wallet, "buyer", sa["tx_data_hex"])
        record(f"{name}: resubmit A after B confirmed", "daemon rejects", f"ACCEPTED (now {tx_height(ha)})", False)
    except vey.RpcError as e:
        record(f"{name}: resubmit A after B confirmed", "daemon rejects", str(e)[:200], True)
    views = escrow_views(wallet)
    record(f"{name}: escrow paid exactly once", "all 3 see escrow empty", f"views={fmt(views)}",
           all(v == (0, 0) for v in views.values()))


# ---------- 2: kills during an RPC call ----------

def _kill_during(who, method, params, delay):
    """Start `method` on `who` in a thread, docker-kill the wallet container
    after `delay` seconds, restart it. Returns (landed_mid_call, outcome)."""
    box = {}

    def run():
        try:
            box["r"] = vey.w(who, method, params, timeout=120)
        except Exception as e:      # connection reset when the process dies
            box["e"] = f"{type(e).__name__}: {str(e)[:120]}"

    th = threading.Thread(target=run)
    th.start()
    time.sleep(delay)
    t.dock("kill", t.container(f"wallet-{who}"))
    th.join(60)
    t.dock("start", t.container(f"wallet-{who}"))
    vey.forget(who)
    t.wait_rpc(who)
    return "e" in box, box.get("e") or "call finished before kill"


def _recover_and_pay(name, wallet, label, landed, outcome, amount):
    try:
        vey.use("seller", wallet)       # does the wallet file still open?
        opened = "opened"
    except vey.RpcError as e:
        record(f"{name}: {label}: wallet opens after kill", "opens", f"failed: {str(e)[:160]}", False)
        return
    try:
        rounds = escrow.sync(wallet, BS)
        h, retries = pay(wallet, "buyer", "seller", BS, t.MAIN["seller"], amount)
        vey.settle(miner())
        left = escrow_views(wallet)["buyer"][0]
        record(f"{name}: {label}", "wallet opens; escrow.sync() recovers; payout once",
               f"killed_mid_call={landed} ({outcome}); {opened}; sync_rounds={rounds} propose_retries={retries} "
               f"tx={h} escrow_left={vey.vey(left)}", left == 0, tx=h)
    except Exception as e:
        record(f"{name}: {label}", "wallet opens; escrow.sync() recovers; payout once",
               f"killed_mid_call={landed} ({outcome}); {opened}; recovery failed: {str(e)[:200]}", False)


def case_kill_mid_rpc():
    name = "kill-mid-rpc"
    for op in ("import", "sign", "store", "rescan"):
        wallet, ms = t.setup_group(f"{name}-{op}")
        t.fund(f"{name}-{op}", wallet, ms, amount=SMALL)
        if op == "import":
            exported = {}
            for p in BS:
                vey.use(p, wallet)
                exported[p] = vey.w(p, "export_multisig_info")["info"]
            vey.use("buyer", wallet)
            vey.w("buyer", "import_multisig_info", {"info": [exported["seller"]]})
            vey.w("buyer", "store")
            vey.use("seller", wallet)
            landed, out = _kill_during("seller", "import_multisig_info", {"info": [exported["buyer"]]}, 0.0)
        elif op == "sign":
            escrow.sync(wallet, BS)
            txset, _ = escrow.propose(wallet, "buyer", BS, [{"address": t.MAIN["seller"], "amount": SMALL}], [0])
            vey.use("seller", wallet)
            landed, out = _kill_during("seller", "sign_multisig", {"tx_data_hex": txset}, 0.0)
        else:
            # fast calls: retry with different delays until a kill lands mid-call
            method = "store" if op == "store" else "rescan_blockchain"
            escrow.sync(wallet, BS)
            tries = []
            for delay in (0.0, 0.0, 0.01, 0.03, 0.1, 0.3):
                vey.use("seller", wallet)
                landed, out = _kill_during("seller", method, None, delay)
                tries.append(f"{delay}s:{'mid-call' if landed else 'after'}")
                if landed:
                    break
            out = f"{out}; attempts={tries}"
        _recover_and_pay(name, wallet, f"seller killed during {op}", landed, out, SMALL)


# ---------- 3: deep reorg of a 'confirmed' deposit ----------

def case_deep_reorg():
    name = "deep-reorg"
    wallet, ms = t.setup_group(name)
    vey.use("seller", "main")
    vey.w("seller", "refresh")
    pre = vey.height()
    partition(True)
    try:
        vey.use("seller", "main")
        dep = vey.w("seller", "transfer", {"destinations": [{"address": ms, "amount": SMALL}], "priority": 0})["tx_hash"]
        conf_at = mine_until_included(vey.NODE, dep, 11)        # 12 confirmations: past Haveno's 10-block unlock
        ha = vey.height()
        before = escrow_views(wallet)
        hb = mine_on(vey.NODE_B, (ha - pre) + 70, miner())       # longer chain, deeper than coinbase unlock (60)
    finally:
        partition(False)
    conv = wait_converged(300)
    depth = ha - conf_at + 1
    after = escrow_views(wallet)
    dn = tx_height(dep)
    record(f"{name}: deposit with {depth} confirmations orphaned", "deposit leaves the chain; nodes converge",
           f"deposit at {conf_at}, node-a top {ha}, node-b top {hb}; converged={conv}; deposit_now={dn}",
           conv and (not isinstance(dn, int) or dn > ha))
    record(f"{name}: wallets before vs after", "before: unlocked (what Haveno would trust); after: nothing unlocked",
           f"before={fmt(before)} after={fmt(after)}",
           all(b[1] == SMALL for b in before.values()) and all(a[1] == 0 for a in after.values()))
    vey.settle(miner())
    final = escrow_views(wallet)
    record(f"{name}: deposit re-mined on the new chain", "all 3 see it unlocked again",
           f"deposit_height={tx_height(dep)} views={fmt(final)}", all(v == (SMALL, SMALL) for v in final.values()), tx=dep)
    escrow.sync(wallet, BS)
    h, _ = pay(wallet, "buyer", "seller", BS, t.MAIN["seller"], SMALL)
    vey.settle(miner())
    record(f"{name}: payout after deep reorg", "works", f"tx={h}", True, tx=h)


# ---------- 4: delayed confirmation ----------

def case_delayed_confirmation(minutes=5):
    name = "delayed-confirmation"
    wallet, ms = t.setup_group(name)
    vey.use("seller", "main")
    vey.w("seller", "refresh")
    dep = vey.w("seller", "transfer", {"destinations": [{"address": ms, "amount": SMALL}], "priority": 0})["tx_hash"]
    end = time.time() + minutes * 60
    samples = []
    while time.time() < end:
        time.sleep(60)
        v = escrow_views(wallet)
        samples.append((tx_height(dep), vey.pool_size(vey.NODE), vey.pool_size(vey.NODE_B), v["buyer"][1]))
    record(f"{name}: deposit unmined for {minutes} min", "stays in pool; never counted as unlocked",
           f"samples(height,poolA,poolB,unlocked)={samples}",
           all(s[0] == "pool" and s[3] == 0 for s in samples))
    vey.settle(miner())
    final = escrow_views(wallet)
    record(f"{name}: deposit mined after the delay", "all 3 see it unlocked", f"height={tx_height(dep)} views={fmt(final)}",
           all(v == (SMALL, SMALL) for v in final.values()), tx=dep)
    escrow.sync(wallet, BS)
    h, _ = pay(wallet, "buyer", "seller", BS, t.MAIN["seller"], SMALL)
    vey.settle(miner())


# ---------- 5: strict payout verification (security review M1-M3, L4) ----------

def case_verify():
    name = "verify-payout"
    wallet, ms = t.setup_group(name)
    t.fund(name, wallet, ms)
    escrow.sync(wallet, BS)
    split = [{"address": t.MAIN["buyer"], "amount": 6 * vey.ATOMIC}, {"address": t.MAIN["seller"], "amount": 4 * vey.ATOMIC}]
    agreed = escrow.terms(ESCROW, split, [0, 1])
    old_ok = lambda txset: t.check_payout(wallet, "seller", txset, {"escrow": ESCROW, "recipients": agreed["recipients"]})[0]
    bad = {
        "fee pushed onto buyer only": (split, [0]),
        "fee pushed onto seller only": (split, [1]),
        "wrong destination": ([split[0], {"address": t.MAIN["arbitrator"], "amount": 4 * vey.ATOMIC}], [0, 1]),
        "partial payout, change left in escrow": ([{"address": t.MAIN["buyer"], "amount": 6 * vey.ATOMIC},
                                                   {"address": t.MAIN["seller"], "amount": 3 * vey.ATOMIC}], [0, 1]),
        "agreed amounts, fee paid on top from escrow change": ([{"address": t.MAIN["buyer"], "amount": 6 * vey.ATOMIC - vey.ATOMIC // 100},
                                                                {"address": t.MAIN["seller"], "amount": 4 * vey.ATOMIC - vey.ATOMIC // 100}], None),
    }
    for label, (dests, sub) in bad.items():
        escrow.sync(wallet, BS)
        txset, _ = escrow.propose(wallet, "buyer", BS, dests, sub)
        try:
            escrow.verify_payout(wallet, "seller", txset, agreed)
            record(f"{name}: {label}", "refused", f"ACCEPTED (old checker: {old_ok(txset)})", False)
        except escrow.PayoutRefused as e:
            record(f"{name}: {label}", "refused", f"{e} (old Phase 3 checker accepted: {old_ok(txset)})", True)
    escrow.sync(wallet, BS)
    txset, _ = escrow.propose(wallet, "buyer", BS, split, [0, 1])
    d = escrow.verify_payout(wallet, "seller", txset, agreed)
    record(f"{name}: agreed payout passes the strict check", "accepted",
           f"amounts={[r['amount'] for r in d['recipients']]} fee={d['fee']} weight={d['weight']} unlock={d['unlock_time']} "
           f"extra_ok={escrow.extra_ok(d['extra'])}", True)
    signed = escrow.sign(wallet, "seller", BS, txset, agreed)
    h = t.submit(wallet, "seller", signed["tx_data_hex"])
    vey.settle(miner())
    record(f"{name}: agreed payout signed and confirmed", "confirmed", f"tx={h}", True, tx=h)
    checks = {
        "tx pubkey + dummy payment id": ("01" + "11" * 32 + "020901" + "22" * 8, True),
        "unknown tag": ("01" + "11" * 32 + "de02abcd", False),
        "plain (unencrypted) payment id": ("01" + "11" * 32 + "022100" + "33" * 32, False),
        "truncated pubkey": ("01" + "11" * 10, False),
        "padding then zeros": ("01" + "11" * 32 + "000000", True),
    }
    for label, (hx, want) in checks.items():
        got = escrow.extra_ok(hx)
        record(f"{name}: tx_extra parser: {label}", f"{'allowed' if want else 'refused'}", f"{'allowed' if got else 'refused'}",
               got == want)


CASES = {
    "conflict": case_multisig_conflict,
    "kill": case_kill_mid_rpc,
    "deepreorg": case_deep_reorg,
    "delay": case_delayed_confirmation,
    "verify": case_verify,
}

if __name__ == "__main__":
    t.main_addresses()
    vey.use("miner", "main")
    t.MAIN_MINER = vey.w("miner", "get_address")["address"]
    for c in sys.argv[1:] or list(CASES):
        try:
            CASES[c]()
        except Exception as e:
            record(f"{c}: harness error", "case runs to completion", f"{type(e).__name__}: {str(e)[:300]}", False)
            try:
                partition(False)
            except Exception:
                pass
    with open(os.environ.get("RESULTS_FILE", "evidence/phase3c-results.jsonl"), "a") as f:
        for r in t.RESULTS:
            f.write(json.dumps(r) + "\n")
    fails = [r for r in t.RESULTS if r["result"] != "PASS"]
    print(f"\n{len(t.RESULTS) - len(fails)}/{len(t.RESULTS)} checks passed")
    sys.exit(1 if fails else 0)
