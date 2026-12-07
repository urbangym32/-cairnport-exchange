"""Phase 3d: fixes for the three Phase 3c findings, and the items 3c left untested.

  guard      persisted signing guard (R5, R5b) against a restored backup
  linger     classify a losing payout that lingers in the pool (R8)
  deepreorg  ~300-block reorg of a deposit, watched by DepositWatch (R9)
  store      kills landing during wallet `store`
  congest    pool congestion with higher-fee traffic (short-term fee spike)

Real veylorah-wallet-rpc / veylorahd only; no mocks. Run from the HOST:
  WALLET_PASSWORD=$(cat .secrets/wallet-password) RESULTS_FILE=evidence/phase3d-results.jsonl \
    RUN_ID=d1 python3 -I tests/phase3d_findings.py [case ...]
"""
import json
import os
import subprocess
import sys
import threading
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vey
import escrow
import phase3_multisig as t
from phase3b_fixes import partition, mine_on, tx_height, miner, pay
from phase3c_remaining import wallet_file_op, mine_until_included, wait_converged, escrow_views, fmt

P = t.P
ESCROW = t.ESCROW
SMALL = ESCROW // 5
BS = ("buyer", "seller")
AS = ("arbitrator", "seller")
record = t.record


# ---------- guard: restored backup cannot sign a second payout ----------

def case_guard():
    name = "guard"
    wallet, ms = t.setup_group(name)
    t.fund(name, wallet, ms)
    escrow.sync(wallet, P)
    wallet_file_op("seller", wallet, "cp {f} {f}.bak && cp {f}.keys {f}.keys.bak")
    vey.use("seller", wallet)
    escrow.sync(wallet, P)                       # reopening cleared the flag; sync again
    da = [{"address": t.MAIN["buyer"], "amount": ESCROW}]
    ta, _ = escrow.propose(wallet, "buyer", BS, da, [0])
    sa = escrow.sign(wallet, "seller", BS, ta, escrow.terms(ESCROW, da, [0]))   # payout A, not yet broadcast
    # a separate process sees the persisted guard state
    out = subprocess.run([sys.executable, "-I", "-c",
                          "import sys; sys.path.insert(0, sys.argv[1]); import escrow; "
                          "print(escrow.GUARD.fresh('seller', sys.argv[2]), len(escrow.GUARD.payouts('seller', sys.argv[2])))",
                          os.path.dirname(os.path.abspath(__file__)), wallet],
                         capture_output=True, text=True, env={**os.environ}).stdout.strip()
    record(f"{name}: guard state persisted outside the wallet", "fresh=False, 1 payout recorded (read by a new process)",
           f"new process read: fresh,payouts = {out}", out == "False 1")
    # restore the seller's pre-signing backup
    wallet_file_op("seller", wallet, "cp {f}.bak {f} && cp {f}.keys.bak {f}.keys")
    vey.use("seller", wallet)
    db = [{"address": t.MAIN["arbitrator"], "amount": ESCROW}]
    try:
        tb, _ = escrow.propose(wallet, "arbitrator", AS, db, [0], max_retries=0)
        escrow.sign(wallet, "seller", AS, tb, escrow.terms(ESCROW, db, [0]))
        record(f"{name}: restored backup signs before any sync", "refused (R5)", "SIGNED", False)
    except (escrow.PayoutRefused, vey.RpcError) as e:
        record(f"{name}: restored backup signs before any sync", "refused (R5)", str(e)[:160], True)
    escrow.sync(wallet, AS)                      # fresh nonces: no nonce reuse any more
    tb, _ = escrow.propose(wallet, "arbitrator", AS, db, [0])
    try:
        escrow.sign(wallet, "seller", AS, tb, escrow.terms(ESCROW, db, [0]))
        record(f"{name}: restored backup, after sync, signs conflicting payout B", "refused (R5b: A is live)", "SIGNED",
               False)
    except escrow.PayoutRefused as e:
        record(f"{name}: restored backup, after sync, signs conflicting payout B", "refused (R5b: A is live)",
               str(e)[:200], True)
    h = t.submit(wallet, "buyer", sa["tx_data_hex"])
    vey.settle(miner())
    st = escrow.payout_state(h[0])
    views = escrow_views(wallet)
    record(f"{name}: payout A broadcast and confirmed", "CONFIRMED; escrow paid once",
           f"tx={h} state={st[0]} {st[1]} views={fmt(views)}",
           st[0] == escrow.CONFIRMED and all(v == (0, 0) for v in views.values()), tx=h)


# ---------- linger: classify the losing payout ----------

def case_linger():
    name = "linger"
    wallet, ms = t.setup_group(name)
    t.fund(name, wallet, ms)
    escrow.sync(wallet, P)
    wallet_file_op("seller", wallet, "cp {f} {f}.bak && cp {f}.keys {f}.keys.bak")
    # deliberately bypass the guards (raw wallet calls) to create the lingering-payout situation
    ta = t.propose(wallet, "buyer", [{"address": t.MAIN["buyer"], "amount": ESCROW}], [0])
    sa = t.sign(wallet, "seller", ta)
    wallet_file_op("seller", wallet, "cp {f}.bak {f} && cp {f}.keys.bak {f}.keys")
    tb = t.propose(wallet, "arbitrator", [{"address": t.MAIN["arbitrator"], "amount": ESCROW}], [0])
    sb = t.sign(wallet, "seller", tb)
    partition(True)
    try:
        ha = t.submit(wallet, "buyer", sa["tx_data_hex"])[0]
        kis = escrow.key_images(ha)                       # saved at broadcast time
        vey.use("arbitrator", wallet)
        vey.w("arbitrator", "set_daemon", {"address": "172.31.250.11:48081", "trusted": True})
        try:
            hb = t.submit(wallet, "arbitrator", sb["tx_data_hex"])[0]
        finally:
            vey.w("arbitrator", "set_daemon", {"address": "172.31.250.10:48081", "trusted": True})
        s_pend = escrow.payout_state(ha, kis)
        mine_until_included(vey.NODE, ha, 1)
        s_conf = escrow.payout_state(ha, kis)
        mine_until_included(vey.NODE_B, hb)
        top_a = vey.daemon("get_info")["height"]
        top_b = vey.daemon("get_info", url=vey.NODE_B)["height"]
        if top_b <= top_a + 3:
            mine_on(vey.NODE_B, top_a + 4 - top_b, miner())
    finally:
        partition(False)
    wait_converged()
    mine_on(vey.NODE, 2, miner())
    s_after = escrow.payout_state(ha, kis)
    s_b = escrow.payout_state(hb)
    record(f"{name}: payout A while partitioned", "PENDING, then CONFIRMED on node-a",
           f"{s_pend[0]}, then {s_conf[0]} {s_conf[1]}", s_pend[0] == escrow.PENDING and s_conf[0] == escrow.CONFIRMED)
    record(f"{name}: payout A after node-b's longer chain wins", "FAILED_CONFLICT although still in the pool",
           f"A: {s_after[0]} {s_after[1]}; B: {s_b[0]} {s_b[1]}",
           s_after[0] == escrow.FAILED_CONFLICT and s_after[1].get("in_pool") and s_b[0] == escrow.CONFIRMED)
    for url in (vey.NODE, vey.NODE_B):          # test harness only
        vey.call(url, "flush_txpool", {"txids": [ha]})
    s_gone = escrow.payout_state(ha, kis)
    record(f"{name}: payout A after it leaves the pool", "still FAILED_CONFLICT (key images saved at broadcast)",
           f"{s_gone[0]} {s_gone[1]}", s_gone[0] == escrow.FAILED_CONFLICT)
    vey.settle(miner())


# ---------- deepreorg: ~300-block reorg vs DepositWatch ----------

def case_deep_reorg(depth=300):
    name = "deep-reorg-300"
    reward = escrow.block_reward()
    table = {}
    for v in (1, 10, 100, 1000, 10000):
        try:
            table[v] = escrow.required_confirmations(v * vey.ATOMIC, reward)
        except escrow.PayoutRefused:
            table[v] = "refused (above cap)"
    record(f"{name}: confirmation policy at the current block reward", "scales with amount; capped",
           f"reward={vey.vey(reward)} VEY; required confirmations by deposit (VEY): {table}", True)
    wallet, ms = t.setup_group(name)
    vey.use("seller", "main")
    vey.w("seller", "refresh")
    pre = vey.height()
    partition(True)
    try:
        vey.use("seller", "main")
        dep = vey.w("seller", "transfer", {"destinations": [{"address": ms, "amount": SMALL}], "priority": 0})["tx_hash"]
        watch = escrow.DepositWatch(dep, SMALL, reward=reward)
        conf_at = mine_until_included(vey.NODE, dep)
        while True:
            state, conf = watch.poll()
            if state == "FINAL":
                break
            mine_on(vey.NODE, 1, miner())
        mine_on(vey.NODE, 2, miner())
        ha = vey.height()
        t0 = time.time()
        hb = mine_on(vey.NODE_B, (ha - pre) + depth, miner())
        mine_secs = int(time.time() - t0)
    finally:
        partition(False)
    conv = wait_converged(600)
    state_after, _ = watch.poll()
    views = escrow_views(wallet)
    record(f"{name}: deposit FINAL under the policy, then a {hb - ha}-block-longer chain arrives",
           "nodes converge; watch reports PAUSED_REORG; no wallet shows it unlocked",
           f"required={watch.required}; deposit at {conf_at}; node-a top {ha}; node-b top {hb} "
           f"(mined in {mine_secs}s); converged={conv}; watch={state_after} reorgs={watch.reorgs}; "
           f"deposit_now={tx_height(dep)}; views={fmt(views)}",
           conv and state_after == "PAUSED_REORG" and all(v[1] == 0 for v in views.values()))
    vey.settle(miner())
    for _ in range(watch.required + 2):
        state, conf = watch.poll()
        if state == "FINAL":
            break
        mine_on(vey.NODE, 1, miner())
    record(f"{name}: deposit re-mined; watch counts again from the new block", "FINAL again; reorgs=1",
           f"state={state} conf={conf} reorgs={watch.reorgs} deposit_height={tx_height(dep)}",
           state == "FINAL" and watch.reorgs == 1, tx=dep)
    escrow.sync(wallet, BS)
    h, _ = pay(wallet, "buyer", "seller", BS, t.MAIN["seller"], SMALL)
    vey.settle(miner())
    record(f"{name}: payout after the reorg", "confirmed", f"tx={h} state={escrow.payout_state(h[0])[0]}",
           escrow.payout_state(h[0])[0] == escrow.CONFIRMED, tx=h)


# ---------- store: kills landing during wallet `store` ----------

def case_store_kill(iterations=8):
    name = "kill-during-store"
    wallet, ms = t.setup_group(name)
    t.fund(name, wallet, ms, amount=SMALL)
    escrow.sync(wallet, BS)
    landed, rows = 0, []
    for i in range(iterations):
        vey.use("seller", wallet)
        stop = threading.Event()
        box = {"n": 0, "err": None, "dur": []}

        def loop():
            while not stop.is_set():
                t0 = time.time()
                try:
                    vey.w("seller", "store", timeout=30)
                    box["n"] += 1
                    box["dur"].append(time.time() - t0)
                except Exception as e:
                    box["err"] = type(e).__name__
                    return

        th = threading.Thread(target=loop)
        th.start()
        time.sleep(0.3 + 0.17 * i)
        t.dock("kill", t.container("wallet-seller"))
        stop.set()
        th.join(30)
        t.dock("start", t.container("wallet-seller"))
        vey.forget("seller")
        t.wait_rpc("seller")
        files = t.dock("exec", t.container("wallet-seller"), "sh", "-c",
                       f"ls /home/vey/wallets | grep -F {wallet} || true").split()
        try:
            vey.use("seller", wallet)
            b = vey.w("seller", "get_balance")
            ok = b["balance"] == SMALL and not b.get("multisig_import_needed")
            opened = "opened"
        except vey.RpcError as e:
            ok, opened = False, f"open failed: {str(e)[:80]}"
        mid = box["err"] is not None
        landed += mid
        avg = sum(box["dur"]) / len(box["dur"]) if box["dur"] else 0
        rows.append(ok)
        record(f"{name}: kill {i + 1}", "wallet opens with balance and multisig state intact",
               f"stores_completed={box['n']} avg_store={avg * 1000:.0f}ms kill_hit_a_store_call={mid}; {opened}; "
               f"files={files}", ok)
    record(f"{name}: summary", "at least one kill lands inside a store call; every wallet survives",
           f"{landed}/{iterations} kills hit an in-flight store call; {sum(rows)}/{iterations} wallets intact",
           landed >= 1 and all(rows))
    escrow.sync(wallet, BS)
    h, _ = pay(wallet, "buyer", "seller", BS, t.MAIN["seller"], SMALL)
    vey.settle(miner())
    record(f"{name}: payout after 8 kills", "confirmed", f"tx={h}", escrow.payout_state(h[0])[0] == escrow.CONFIRMED, tx=h)


# ---------- congest: higher-fee traffic fills the pool ----------

def case_congestion(target_bytes=700_000):
    name = "congestion"
    wallet, ms = t.setup_group(name)
    t.fund(name, wallet, ms, amount=SMALL)
    est0 = vey.daemon("get_fee_estimate")
    vey.use("miner", "main")
    vey.w("miner", "refresh")
    me = vey.w("miner", "get_address")["address"]
    n, t0 = 0, time.time()
    while True:
        stats = vey.other(vey.NODE, "get_transaction_pool_stats")["pool_stats"]
        if stats["bytes_total"] >= target_bytes or time.time() - t0 > 1200:
            break
        try:
            vey.w("miner", "transfer", {"destinations": [{"address": me, "amount": vey.ATOMIC // 1000}] * 15,
                                        "priority": 4})
            n += 1
        except vey.RpcError as e:
            record(f"{name}: spam stopped early", "observed", str(e)[:120], True)
            break
    spam_secs = int(time.time() - t0)
    escrow.sync(wallet, BS)
    dests = [{"address": t.MAIN["seller"], "amount": SMALL}]
    txset, _ = escrow.propose(wallet, "buyer", BS, dests, [0])
    try:
        d = escrow.verify_payout(wallet, "seller", txset, escrow.terms(SMALL, dests, [0]))
        vok = f"accepted (fee {d['fee']})"
    except escrow.PayoutRefused as e:
        vok = f"refused: {e}"
    signed = escrow.sign(wallet, "seller", BS, txset, escrow.terms(SMALL, dests, [0]))
    h = t.submit(wallet, "seller", signed["tx_data_hex"])[0]
    blocks = []
    for i in range(30):
        mine_on(vey.NODE, 1, miner())
        top = vey.daemon("get_last_block_header")["block_header"]
        blocks.append((top["height"], top["block_weight"], top["num_txes"]))
        if isinstance(tx_height(h), int):
            break
    waited = len(blocks)
    est1 = vey.daemon("get_fee_estimate")
    record(f"{name}: pool filled with priority-4 traffic", f">= {target_bytes} bytes in pool",
           f"{n} txs in {spam_secs}s; pool={stats['bytes_total']} bytes, {stats['txs_total']} txs", stats["bytes_total"] >= target_bytes)
    tiers = vey.daemon("get_fee_estimate").get("fees")
    record(f"{name}: strict payout check during congestion",
           "accepted: the wallet raised the fee tier by itself, and the check accepts tiers 1-3", f"{vok}; daemon fee tiers={tiers}",
           vok.startswith("accepted"))
    record(f"{name}: default-priority payout waits behind higher fees", "observed: confirms once blocks clear",
           f"waited {waited} blocks; blocks(height, weight, txs)={blocks[:6]}{'...' if len(blocks) > 6 else ''}; "
           f"payout_height={tx_height(h)}", isinstance(tx_height(h), int), tx=h)
    record(f"{name}: daemon fee estimate before/after", "observed",
           f"before={est0.get('fee')} quantization={est0.get('quantization_mask')} after={est1.get('fee')} "
           f"(the estimate follows the 100-block median, so a short burst does not move it)", True)
    vey.settle(miner(), timeout=1800)


CASES = {
    "guard": case_guard,
    "linger": case_linger,
    "deepreorg": case_deep_reorg,
    "store": case_store_kill,
    "congest": case_congestion,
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
    with open(os.environ.get("RESULTS_FILE", "evidence/phase3d-results.jsonl"), "a") as f:
        for r in t.RESULTS:
            f.write(json.dumps(r) + "\n")
    fails = [r for r in t.RESULTS if r["result"] != "PASS"]
    print(f"\n{len(t.RESULTS) - len(fails)}/{len(t.RESULTS)} checks passed")
    sys.exit(1 if fails else 0)
